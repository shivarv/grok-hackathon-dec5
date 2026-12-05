"""Deterioration prediction for Tipping Point AI (Person 2 module).

Model: absorbing Markov chains on NBI condition ratings, estimated from
annual (exactly one NBI year apart) transitions in the rating history.

* States are ratings 9, 8, 7, 6, 5 and one absorbing state "Poor" (<= 4).
  Making Poor absorbing turns P^h into a first-passage probability: the
  chance of entering Poor at least once within h years (not the chance of
  still being Poor at year h).
* Default ("component") model: one chain per FHWA component (deck,
  superstructure, substructure, culvert). A bridge enters Poor when its
  lowest component reaches 4, so its risk is
  ``1 - prod_c (1 - p_c(h))`` under the stated assumption that components
  move independently given their current ratings.
* Rows are estimated with hierarchical shrinkage (empirical Bayes): each
  component's row is pulled toward the all-component pooled row with
  ``shrinkage`` pseudo-observations, so sparse states (rating 9, culverts)
  fall back to the pooled estimate smoothly. Pooled rows get a weak
  structured prior (half a pseudo-count on "stay", half on "drop one").
* Optional age adjustment (``age_bands``) adds a time-inhomogeneous layer
  keyed on effective age (years since reconstruction, else since built);
  it is off by default because it did not help on pre-2015 validation.
* Uncertainty: rows are re-sampled from their Dirichlet posteriors
  (same hierarchy) and the 5th-95th percentile of the resulting risk is
  reported as a 90% interval.
* Calibration: the raw chain over-predicted events in every past window, so
  ``risk_probability`` applies one hazard-scale factor
  ``P = 1 - (1 - P_raw)^lambda`` fitted by maximum likelihood on earlier
  windows whose outcomes were complete by the as-of year (for a 2015
  prediction: 2005-2010, 2005-2015 and 2010-2015 only). It is monotone, so
  rankings are identical to the raw model; ``risk_probability_raw`` keeps
  the uncalibrated value.

Leakage control: a model "as of" year Y is trained only on transitions
whose later year is <= Y, and a bridge's state is read from its record in
year Y (or the latest earlier record). Nothing after Y is read.

This predicts the recorded NBI condition under historical maintenance
patterns. It does not predict structural failure and does not say what
would happen without maintenance.
"""

from __future__ import annotations

import copy
import math
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

import data_loader as dl

# ---------------------------------------------------------------------------
# State space
# ---------------------------------------------------------------------------

STATE_LABELS = ["9", "8", "7", "6", "5", "Poor"]
N_STATES = len(STATE_LABELS)
POOR = N_STATES - 1
COMPONENTS = list(dl.COMPONENT_COLUMNS)  # deck, superstructure, substructure, culvert

MIN_HORIZON, MAX_HORIZON = 1, 30
DEFAULT_SAMPLES = 300
STALE_RECORD_LIMIT_YEARS = 2


def state_index(rating: int) -> int:
    """Rating 9..5 -> index 0..4; any rating <= 4 -> the absorbing Poor index."""
    rating = int(rating)
    if rating <= dl.POOR_MAX_RATING:
        return POOR
    return 9 - min(rating, 9)


@dataclass(frozen=True)
class ModelConfig:
    """Model settings. Frozen so it can key caches."""

    level: str = "component"  # "component" (default) or "overall" (lowest rating only)
    age_bands: tuple[int, ...] = ()  # lower bounds of effective-age bands, e.g. (0, 30, 60)
    shrinkage: float = 20.0  # pseudo-observations pulling a row toward its parent row
    prior_strength: float = 1.0  # structured prior on pooled rows (stay / drop one)
    train_start_year: int = dl.RELIABLE_HISTORY_START_YEAR
    n_samples: int = DEFAULT_SAMPLES
    seed: int = 20261205

    @property
    def name(self) -> str:
        parts = ["Markov transition model"]
        parts.append("component-level" if self.level == "component" else "lowest-rating")
        parts.append(f"age-adjusted {list(self.age_bands)}" if self.age_bands else "pooled across ages")
        return f"{parts[0]} ({', '.join(parts[1:])}; first passage to Poor)"


DEFAULT_CONFIG = ModelConfig()
RATING_ONLY_CONFIG = ModelConfig(level="overall")


# ---------------------------------------------------------------------------
# Transition extraction
# ---------------------------------------------------------------------------


def _effective_age(frame: pd.DataFrame) -> pd.Series:
    eff = frame["years_since_reconstruction"].astype("Float64")
    return eff.where(eff.notna(), frame["age"].astype("Float64"))


def collect_transitions(train_end_year: int, config: ModelConfig = DEFAULT_CONFIG) -> pd.DataFrame:
    """Annual transitions (t, t+1) with train_start_year <= t and t+1 <= train_end_year.

    Returns one row per (bridge, year, unit) with ``unit`` = component name
    (component model) or ``"overall"``. Pairs more than one NBI year apart
    and unrated years are skipped; transitions out of Poor are not needed
    (Poor is absorbing) and are dropped.
    """
    hist = dl.load_history()
    hist = hist.sort_values(["bridge_id", "year"])
    nxt = hist.groupby("bridge_id", sort=False).shift(-1)
    consecutive = (nxt["year"] - hist["year"] == 1) & (hist["year"] >= config.train_start_year) & (
        nxt["year"] <= train_end_year
    )
    eff_age = _effective_age(hist)
    units = COMPONENTS if config.level == "component" else ["overall_rating"]
    frames = []
    for unit in units:
        ok = consecutive & hist[unit].notna() & nxt[unit].notna()
        if not ok.any():
            continue
        part = pd.DataFrame(
            {
                "bridge_id": hist.loc[ok, "bridge_id"].values,
                "year": hist.loc[ok, "year"].astype(int).values,
                "unit": "overall" if unit == "overall_rating" else unit,
                "from_rating": hist.loc[ok, unit].astype(int).values,
                "to_rating": nxt.loc[ok, unit].astype(int).values,
                "effective_age": eff_age[ok].astype(float).values,
            }
        )
        frames.append(part)
    if not frames:
        return pd.DataFrame(columns=["bridge_id", "year", "unit", "from_rating", "to_rating", "effective_age"])
    out = pd.concat(frames, ignore_index=True)
    out = out[out["from_rating"] > dl.POOR_MAX_RATING].reset_index(drop=True)
    out["from_state"] = out["from_rating"].map(state_index)
    out["to_state"] = out["to_rating"].map(state_index)
    return out


def _counts(frame: pd.DataFrame) -> np.ndarray:
    counts = np.zeros((N_STATES, N_STATES))
    if len(frame):
        np.add.at(counts, (frame["from_state"].to_numpy(int), frame["to_state"].to_numpy(int)), 1.0)
    counts[POOR, :] = 0.0
    return counts


def _structured_prior(strength: float) -> np.ndarray:
    prior = np.zeros((N_STATES, N_STATES))
    for i in range(POOR):
        prior[i, i] += strength / 2.0
        prior[i, i + 1] += strength / 2.0
    return prior


def _normalize(alpha: np.ndarray) -> np.ndarray:
    matrix = np.zeros_like(alpha, dtype=float)
    for i in range(POOR):
        total = alpha[i].sum()
        matrix[i] = alpha[i] / total if total > 0 else np.eye(N_STATES)[i]
    matrix[POOR, :] = 0.0
    matrix[POOR, POOR] = 1.0
    return matrix


def _band_of(age: float | None, bands: tuple[int, ...]) -> int | None:
    if not bands or age is None or (isinstance(age, float) and math.isnan(age)):
        return None
    band = 0
    for k, lower in enumerate(bands):
        if age >= lower:
            band = k
    return band


def _band_label(k: int, bands: tuple[int, ...]) -> str:
    lower = bands[k]
    if k + 1 < len(bands):
        return f"{lower}-{bands[k + 1] - 1} years"
    return f"{lower}+ years"


# ---------------------------------------------------------------------------
# Fitted model
# ---------------------------------------------------------------------------


@dataclass
class FittedModel:
    config: ModelConfig
    train_end_year: int
    units: list[str]
    counts_parent: np.ndarray
    counts_unit: dict[str, np.ndarray]
    counts_band: dict[tuple[str, int], np.ndarray]
    matrix_parent: np.ndarray
    matrix_unit: dict[str, np.ndarray]
    matrix_band: dict[tuple[str, int], np.ndarray]
    n_bridge_year_pairs: int
    n_unit_transitions: int
    n_bridges: int
    samples_unit: dict[str, np.ndarray] = field(default_factory=dict)
    samples_band: dict[tuple[str, int], np.ndarray] = field(default_factory=dict)

    # -- matrices -----------------------------------------------------------

    def matrix(self, unit: str, effective_age: float | None) -> np.ndarray:
        band = _band_of(effective_age, self.config.age_bands)
        if band is not None and (unit, band) in self.matrix_band:
            return self.matrix_band[(unit, band)]
        return self.matrix_unit.get(unit, self.matrix_parent)

    def _sample_stack(self, unit: str, effective_age: float | None) -> np.ndarray:
        band = _band_of(effective_age, self.config.age_bands)
        if band is not None and (unit, band) in self.samples_band:
            return self.samples_band[(unit, band)]
        return self.samples_unit[unit]

    # -- first passage ------------------------------------------------------

    def first_passage_curve(self, unit: str, rating: int, effective_age: float | None, horizon: int) -> list[float]:
        """P(unit has entered Poor by year 1..horizon) from ``rating`` now."""
        start = state_index(rating)
        if start == POOR:
            return [1.0] * horizon
        dist = np.zeros(N_STATES)
        dist[start] = 1.0
        curve = []
        for t in range(horizon):
            age_t = None if effective_age is None else effective_age + t
            dist = dist @ self.matrix(unit, age_t)
            curve.append(float(dist[POOR]))
        return curve

    def first_passage_samples(self, unit: str, rating: int, effective_age: float | None, horizon: int) -> np.ndarray:
        start = state_index(rating)
        n = self.config.n_samples
        if start == POOR:
            return np.ones(n)
        dist = np.zeros((n, N_STATES))
        dist[:, start] = 1.0
        for t in range(horizon):
            age_t = None if effective_age is None else effective_age + t
            dist = np.einsum("si,sij->sj", dist, self._sample_stack(unit, age_t))
        return dist[:, POOR]


def _hier_matrix(counts: np.ndarray, parent: np.ndarray, kappa: float) -> np.ndarray:
    alpha = counts + kappa * parent
    return _normalize(alpha)


def _dirichlet_rows(rng: np.random.Generator, alpha: np.ndarray, n: int) -> np.ndarray:
    """Sample n absorbing transition matrices with rows ~ Dirichlet(alpha_row)."""
    out = np.zeros((n, N_STATES, N_STATES))
    for i in range(POOR):
        a = np.clip(alpha[..., i, :], 1e-9, None) if alpha.ndim == 3 else np.clip(alpha[i], 1e-9, None)
        # Gamma trick handles a per-sample alpha (3-D) or a shared one (2-D).
        g = rng.gamma(a if a.ndim == 2 else np.broadcast_to(a, (n, N_STATES)))
        out[:, i, :] = g / g.sum(axis=1, keepdims=True)
    out[:, POOR, POOR] = 1.0
    return out


@lru_cache(maxsize=32)
def fit_model(train_end_year: int, config: ModelConfig = DEFAULT_CONFIG) -> FittedModel:
    """Estimate the chains on transitions ending in or before ``train_end_year``."""
    trans = collect_transitions(int(train_end_year), config)
    units = COMPONENTS if config.level == "component" else ["overall"]
    prior = _structured_prior(config.prior_strength)
    counts_parent = _counts(trans)
    matrix_parent = _normalize(counts_parent + prior)
    counts_unit, matrix_unit = {}, {}
    counts_band, matrix_band = {}, {}
    for unit in units:
        c_unit = _counts(trans[trans["unit"] == unit])
        counts_unit[unit] = c_unit
        if config.level == "component":
            matrix_unit[unit] = _hier_matrix(c_unit, matrix_parent, config.shrinkage)
        else:
            matrix_unit[unit] = matrix_parent
        if config.age_bands:
            sub = trans[trans["unit"] == unit]
            bands = sub["effective_age"].map(lambda a: _band_of(a, config.age_bands))
            for k in range(len(config.age_bands)):
                c_band = _counts(sub[bands == k])
                counts_band[(unit, k)] = c_band
                matrix_band[(unit, k)] = _hier_matrix(c_band, matrix_unit[unit], config.shrinkage)
    if config.level == "overall":
        n_pairs = int(len(trans))
    else:
        n_pairs = int(trans[["bridge_id", "year"]].drop_duplicates().shape[0]) if len(trans) else 0
    model = FittedModel(
        config=config,
        train_end_year=int(train_end_year),
        units=units,
        counts_parent=counts_parent,
        counts_unit=counts_unit,
        counts_band=counts_band,
        matrix_parent=matrix_parent,
        matrix_unit=matrix_unit,
        matrix_band=matrix_band,
        n_bridge_year_pairs=n_pairs,
        n_unit_transitions=int(len(trans)),
        n_bridges=int(trans["bridge_id"].nunique()) if len(trans) else 0,
    )
    _attach_samples(model)
    return model


def _attach_samples(model: FittedModel) -> None:
    cfg = model.config
    rng = np.random.default_rng(cfg.seed + model.train_end_year)
    n = cfg.n_samples
    prior = _structured_prior(cfg.prior_strength)
    parent_s = _dirichlet_rows(rng, model.counts_parent + prior, n)
    for unit in model.units:
        if cfg.level == "component":
            unit_s = _dirichlet_rows(rng, model.counts_unit[unit][None, :, :] + cfg.shrinkage * parent_s, n)
        else:
            unit_s = parent_s
        model.samples_unit[unit] = unit_s
        for k in range(len(cfg.age_bands)):
            key = (unit, k)
            if key in model.counts_band:
                model.samples_band[key] = _dirichlet_rows(
                    rng, model.counts_band[key][None, :, :] + cfg.shrinkage * unit_s, n
                )


def transition_matrix(train_end_year: int = dl.CURRENT_NBI_YEAR, unit: str = "overall", config: ModelConfig | None = None) -> dict:
    """Annual transition matrix (and counts) as JSON for the dashboard.

    ``unit`` is ``"overall"`` (lowest-rating chain) or a component name.
    Rows sum to 1; the Poor row is absorbing by construction.
    """
    if config is None:
        config = RATING_ONLY_CONFIG if unit == "overall" else DEFAULT_CONFIG
    model = fit_model(int(train_end_year), config)
    key = "overall" if config.level == "overall" else unit
    matrix = model.matrix_unit.get(key, model.matrix_parent)
    counts = model.counts_unit.get(key, model.counts_parent)
    return dl.to_jsonable(
        {
            "train_years": [config.train_start_year, int(train_end_year)],
            "unit": key,
            "states": STATE_LABELS,
            "matrix": np.round(matrix, 6).tolist(),
            "counts": counts.astype(int).tolist(),
            "row_observations": counts.sum(axis=1).astype(int).tolist(),
            "model": config.name,
            "note": "Rows: rating this NBI year; columns: rating the next NBI year. Poor (<=4) is absorbing for first-passage risk.",
        }
    )


# ---------------------------------------------------------------------------
# Bridge-level prediction
# ---------------------------------------------------------------------------


def _validate_horizon(years: Any) -> int:
    try:
        h = int(years)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"years must be an integer between {MIN_HORIZON} and {MAX_HORIZON}") from exc
    if not MIN_HORIZON <= h <= MAX_HORIZON:
        raise ValueError(f"years must be between {MIN_HORIZON} and {MAX_HORIZON}, got {h}")
    return h


def _component_ratings(row: pd.Series) -> dict[str, int | None]:
    return {c: (None if pd.isna(row[c]) else int(row[c])) for c in COMPONENTS}


def _trend(rows: pd.DataFrame, as_of_row: pd.Series, lookback: int = 10) -> dict[str, Any]:
    """Rating trajectory over the ``lookback`` years ending at the state year."""
    year = int(as_of_row["year"])
    rated = rows[rows["rated"] & (rows["year"] <= year)]
    window = rated[rated["year"] >= year - lookback]
    start = window.iloc[0] if len(window) else as_of_row
    comp_changes = {}
    for c in COMPONENTS:
        a, b = start[c], as_of_row[c]
        if not pd.isna(a) and not pd.isna(b):
            comp_changes[c] = {"from": int(a), "to": int(b), "change": int(b) - int(a)}
    changes = window["rating_change"].dropna().astype(int)
    return {
        "window_years": [int(start["year"]), year],
        "start_rating": int(start["overall_rating"]),
        "end_rating": int(as_of_row["overall_rating"]),
        "overall_change": int(as_of_row["overall_rating"]) - int(start["overall_rating"]),
        "rating_drops_in_window": int((changes < 0).sum()),
        "rating_improvements_in_window": int((changes > 0).sum()),
        "component_changes": comp_changes,
        "years_at_current_rating": None
        if pd.isna(as_of_row["years_at_current_rating"])
        else int(as_of_row["years_at_current_rating"]),
        "years_since_last_improvement": None
        if pd.isna(as_of_row["years_since_last_improvement"])
        else int(as_of_row["years_since_last_improvement"]),
    }


def _fmt_pct(p: float | None) -> str:
    return "n/a" if p is None else f"{100 * p:.0f}%"


# ---------------------------------------------------------------------------
# Calibration (hazard scaling fitted on past windows only)
# ---------------------------------------------------------------------------

CALIBRATION_HORIZONS = (5, 10)
CALIBRATION_MIN_CUTOFF = 2003  # at least 6 years of training transitions (1997+)
CALIBRATION_STEP = 5


def _apply_scale(p: float, lam: float) -> float:
    """Hazard scaling: P_cal = 1 - (1 - P)^lam (monotone, keeps the ranking)."""
    p = min(max(float(p), 0.0), 1.0)
    return float(1.0 - (1.0 - p) ** lam)


def _effective_age_of(row: pd.Series) -> float | None:
    eff = row["years_since_reconstruction"]
    if pd.isna(eff):
        eff = row["age"]
    return None if pd.isna(eff) else float(eff)


def _raw_point_risk(bridge_id: str, horizon: int, as_of_year: int, model: FittedModel) -> float | None:
    """Uncalibrated first-passage risk without posterior sampling (fast path)."""
    state_row = dl.latest_rated_row(bridge_id, as_of_year)
    if state_row is None:
        return None
    overall = int(state_row["overall_rating"])
    if overall <= dl.POOR_MAX_RATING:
        return 1.0
    comps = _component_ratings(state_row)
    eff_age = _effective_age_of(state_row)
    if model.config.level == "component":
        unit_ratings = {c: r for c, r in comps.items() if r is not None}
    else:
        unit_ratings = {"overall": overall}
    survival = 1.0
    for unit, rating in unit_ratings.items():
        survival *= 1.0 - model.first_passage_curve(unit, rating, eff_age, horizon)[-1]
    return float(min(max(1.0 - survival, 0.0), 1.0))


def _fit_hazard_scale(p: list[float], y: list[int]) -> float:
    """Maximum-likelihood lam for P_cal = 1 - (1 - P)^lam (grid search, lam in [0.1, 5])."""
    p_arr = np.clip(np.asarray(p, dtype=float), 1e-9, 1 - 1e-9)
    y_arr = np.asarray(y, dtype=float)
    grid = np.exp(np.linspace(np.log(0.1), np.log(5.0), 801))
    q = 1.0 - (1.0 - p_arr)[None, :] ** grid[:, None]
    q = np.clip(q, 1e-12, 1 - 1e-12)
    loglik = (y_arr[None, :] * np.log(q) + (1.0 - y_arr)[None, :] * np.log(1.0 - q)).sum(axis=1)
    return float(grid[int(np.argmax(loglik))])


@lru_cache(maxsize=32)
def calibration(as_of_year: int, config: ModelConfig = DEFAULT_CONFIG) -> dict:
    """Fit the hazard-scale factor on past windows whose outcomes are complete by ``as_of_year``.

    Windows: cutoff c = as_of_year - h, c - 5, ... (c >= 2003) for h in 5 and
    10 years. Each window retrains the model on data <= c, predicts the Fair
    cohort at c and labels outcomes with records in (c, c + h] only. So the
    calibration for a 2015 backtest never sees anything after 2015.
    """
    from backtest import build_cohort  # local import: backtest imports this module

    windows, ps, ys = [], [], []
    for h in CALIBRATION_HORIZONS:
        c = int(as_of_year) - h
        while c >= CALIBRATION_MIN_CUTOFF:
            cohort = build_cohort(c, c + h)
            model = fit_model(c, config)
            wp, wy = [], []
            for bid, out in cohort["evaluated"]:
                p = _raw_point_risk(bid, h, c, model)
                if p is not None:
                    wp.append(p)
                    wy.append(int(out["label"]))
            windows.append(
                {
                    "cutoff_year": c,
                    "end_year": c + h,
                    "bridges": len(wp),
                    "events": int(sum(wy)),
                    "expected_events_raw": float(sum(wp)),
                }
            )
            ps.extend(wp)
            ys.extend(wy)
            c -= CALIBRATION_STEP
    method = "Hazard scaling P_cal = 1 - (1 - P_raw)^lambda, lambda fitted by maximum likelihood on past windows"
    if not ps or sum(ys) == 0:
        return dl.to_jsonable(
            {
                "hazard_scale": None,
                "method": method,
                "windows": windows,
                "note": "Not enough completed past windows; raw probabilities are used.",
            }
        )
    lam = _fit_hazard_scale(ps, ys)
    return dl.to_jsonable(
        {
            "hazard_scale": round(lam, 4),
            "method": method,
            "windows": windows,
            "observations": len(ps),
            "events": int(sum(ys)),
            "expected_events_raw": float(sum(ps)),
            "expected_events_calibrated": float(sum(_apply_scale(p, lam) for p in ps)),
            "note": "Monotone transform: rankings are unchanged; only the probability scale moves. "
            "Fitted only on windows that ended by the as-of year.",
        }
    )


def _predict_one(
    bridge_id: str,
    horizon: int,
    as_of_year: int,
    model: FittedModel,
    inv_row: pd.Series,
    calibration_info: dict | None = None,
) -> dict[str, Any]:
    cfg = model.config
    warnings: list[str] = []
    rows = dl.history_for(bridge_id, as_of_year)
    state_row = dl.latest_rated_row(bridge_id, as_of_year)
    bdept, bin_code = dl.bdept_and_bin(bridge_id)
    base = {
        "bridge_id": bridge_id,
        "bdept_no": bdept,
        "bin": bin_code,
        "town": inv_row["town"],
        "cluster": inv_row["cluster"],
        "as_of_year": int(as_of_year),
        "horizon_years": int(horizon),
        "model": cfg.name,
        "training_observations": model.n_bridge_year_pairs,
        "data_label": "DERIVED (real FHWA NBI ratings, linked by the organizers)",
    }
    if state_row is None:
        base.update(
            {
                "observation_year": None,
                "current_rating": None,
                "current_condition": None,
                "risk_probability": None,
                "risk_interval_90": None,
                "eligible_for_preventive": False,
                "already_poor": False,
                "warnings": [f"No rated NBI record for this bridge in or before {as_of_year}; no prediction made."],
                "risk_factors": [],
                "evidence": [],
                "source_records": [{"dataset": dl.HISTORY_FILE, "bridge_id": bridge_id, "years": []}],
            }
        )
        return base

    obs_year = int(state_row["year"])
    if obs_year < as_of_year:
        warnings.append(
            f"Latest rated record is from {obs_year}, {as_of_year - obs_year} year(s) before {as_of_year}; "
            "its ratings are used as the current state."
        )
    if as_of_year - obs_year > STALE_RECORD_LIMIT_YEARS:
        warnings.append("Record is stale; treat this prediction as low confidence.")

    overall = int(state_row["overall_rating"])
    condition = dl.condition_from_rating(overall)
    comps = _component_ratings(state_row)
    lowest = [c for c, r in comps.items() if r is not None and r == overall]
    eff_age = state_row["years_since_reconstruction"]
    if pd.isna(eff_age):
        eff_age = state_row["age"]
    eff_age = None if pd.isna(eff_age) else float(eff_age)
    age = None if pd.isna(state_row["age"]) else int(state_row["age"])

    already_poor = condition == "Poor"
    if cfg.level == "component":
        units = [c for c in COMPONENTS if comps[c] is not None]
        unit_ratings = {c: comps[c] for c in units}
    else:
        units = ["overall"]
        unit_ratings = {"overall": overall}

    curves = {u: model.first_passage_curve(u, r, eff_age, horizon) for u, r in unit_ratings.items()}
    survival = np.ones(horizon)
    for curve in curves.values():
        survival *= 1.0 - np.asarray(curve)
    risk_curve = (1.0 - survival).tolist()
    # Numerical guard: first-passage risk is non-decreasing in the horizon.
    risk_curve = np.maximum.accumulate(np.clip(risk_curve, 0.0, 1.0)).tolist()
    risk = float(risk_curve[-1])

    samples = np.ones(cfg.n_samples)
    for u, r in unit_ratings.items():
        samples *= 1.0 - model.first_passage_samples(u, r, eff_age, horizon)
    samples = 1.0 - samples
    interval = [float(np.percentile(samples, 5)), float(np.percentile(samples, 95))]

    raw_risk, raw_interval = risk, list(interval)
    comp_risk = {u: float(c[-1]) for u, c in curves.items()}
    lam = (calibration_info or {}).get("hazard_scale")
    if lam is not None:
        risk = _apply_scale(risk, lam)
        interval = [_apply_scale(x, lam) for x in interval]
        risk_curve = [_apply_scale(x, lam) for x in risk_curve]
        comp_risk = {u: _apply_scale(v, lam) for u, v in comp_risk.items()}

    if already_poor:
        # Fair-to-Poor risk does not apply; None (not 1.0) so consumers such as the team
        # backend's portfolio never count Poor bridges as "elevated risk" candidates.
        risk, interval, risk_curve = None, None, None
        raw_risk, raw_interval = None, None
        comp_risk = {u: None for u in comp_risk}
        warnings.append(
            "Bridge is already Poor (lowest component rating <= 4): Fair-to-Poor risk does not apply, so "
            "risk_probability is None. It is a rehabilitation/replacement candidate, not a preventive-maintenance candidate."
        )

    by_component = comp_risk if cfg.level == "component" else None
    trend = _trend(rows, state_row)

    # --- explanation: only facts the model actually uses go in risk_factors.
    risk_factors = []
    if cfg.level == "component":
        for c in COMPONENTS:
            r = comps[c]
            if r is not None and r <= 6 and not already_poor:
                risk_factors.append(
                    f"{dl.COMPONENT_LABELS[c]} rated {r}: {_fmt_pct(by_component[c])} chance of reaching Poor within {horizon} years on its own"
                )
        n_at_min = len(lowest)
        if n_at_min >= 2 and not already_poor:
            risk_factors.append(f"{n_at_min} components share the lowest rating of {overall}, so several can trigger Poor")
    else:
        risk_factors.append(f"Current lowest component rating of {overall}")
    if cfg.age_bands and eff_age is not None:
        k = _band_of(eff_age, cfg.age_bands)
        risk_factors.append(f"Effective age {eff_age:.0f} years (age band {_band_label(k, cfg.age_bands)})")

    context = []
    if trend["overall_change"] < 0:
        context.append(
            f"Lowest rating fell from {trend['start_rating']} to {trend['end_rating']} between "
            f"{trend['window_years'][0]} and {trend['window_years'][1]}"
        )
    elif trend["overall_change"] > 0:
        context.append(
            f"Lowest rating improved from {trend['start_rating']} to {trend['end_rating']} between "
            f"{trend['window_years'][0]} and {trend['window_years'][1]} (likely repair or rehabilitation)"
        )
    else:
        context.append(
            f"Lowest rating unchanged at {overall} between {trend['window_years'][0]} and {trend['window_years'][1]}"
        )
    if age is not None:
        context.append(f"Built {int(state_row['year_built'])} ({age} years old in {obs_year})")
    if not pd.isna(state_row["year_reconstructed"]):
        context.append(f"Reconstructed {int(state_row['year_reconstructed'])}")
    if not pd.isna(state_row["adt"]):
        context.append(f"ADT {int(state_row['adt']):,} (as recorded in {obs_year})")

    evidence = [f"{dl.COMPONENT_LABELS[c]}: {r}" for c, r in comps.items() if r is not None]
    evidence.insert(0, f"Lowest component rating in {obs_year}: {overall} ({condition}); lowest component(s): {', '.join(lowest)}")
    for c, ch in trend["component_changes"].items():
        if ch["change"] != 0:
            verb = "declined" if ch["change"] < 0 else "improved"
            evidence.append(
                f"{dl.COMPONENT_LABELS[c]} {verb} from {ch['from']} to {ch['to']} between "
                f"{trend['window_years'][0]} and {trend['window_years'][1]}"
            )
    if trend["years_at_current_rating"] is not None:
        evidence.append(f"At lowest rating {overall} for {trend['years_at_current_rating']} year(s) of NBI records")
    if not already_poor:
        evidence.append(
            f"Estimated probability of entering Poor within {horizon} years: {_fmt_pct(risk)} "
            f"(90% interval {_fmt_pct(interval[0])}-{_fmt_pct(interval[1])})"
        )

    rated_years = rows.loc[rows["rated"], "year"].astype(int).tolist()
    source_records = [
        {
            "dataset": dl.HISTORY_FILE,
            "label": "DERIVED",
            "bridge_id": bridge_id,
            "years": rated_years,
            "state_year": obs_year,
            "fields": [dl.COMPONENT_COLUMNS[c] for c in COMPONENTS] + ["NBI_YEAR", "YEAR_BUILT_027", "YEAR_RECONSTRUCTED_106"],
        },
        {
            "dataset": dl.INVENTORY_FILE,
            "label": "DERIVED",
            "bridge_id": bridge_id,
            "fields": ["TOWN", "CLUSTER"],
            "note": "Used for identification only; current (2025) inventory values are not model inputs.",
        },
    ]
    if as_of_year < dl.CURRENT_NBI_YEAR:
        source_records[1]["note"] = "Identification only (town/cluster); no post-cutoff value is used."

    base.update(
        {
            "observation_year": obs_year,
            "current_rating": overall,
            "current_condition": condition,
            "component_ratings": comps,
            "lowest_components": lowest,
            "risk_probability": risk,
            "risk_interval_90": interval,
            "risk_probability_raw": raw_risk,
            "risk_interval_90_raw": raw_interval,
            "calibration": {
                "applied": lam is not None,
                "hazard_scale": lam,
                "fitted_on_windows": [
                    f"{w['cutoff_year']}-{w['end_year']}" for w in (calibration_info or {}).get("windows", [])
                ],
            },
            "risk_curve": None if risk_curve is None else [{"years": t + 1, "probability": float(p)} for t, p in enumerate(risk_curve)],
            "risk_by_component": by_component,
            "historical_rating_change": trend["overall_change"],
            "historical_change_window": trend["window_years"],
            "trend": trend,
            "age": age,
            "effective_age": eff_age,
            "eligible_for_preventive": condition == "Fair",
            "already_poor": already_poor,
            "risk_factors": risk_factors,
            "context": context,
            "explanation": _explain(bridge_id, horizon, risk, interval, overall, condition, lowest, already_poor),
            "evidence": evidence,
            "model_details": {
                "train_years": [cfg.train_start_year, model.train_end_year],
                "training_observations": model.n_bridge_year_pairs,
                "training_transitions": model.n_unit_transitions,
                "training_bridges": model.n_bridges,
                "level": cfg.level,
                "age_bands": list(cfg.age_bands),
                "shrinkage": cfg.shrinkage,
                "independence_assumption": cfg.level == "component",
            },
            "warnings": warnings,
            "source_records": source_records,
        }
    )
    return base


def _explain(bridge_id, horizon, risk, interval, overall, condition, lowest, already_poor) -> str:
    if already_poor:
        return f"{bridge_id} is already Poor (lowest component rating {overall}); preventive risk does not apply."
    parts = ", ".join(lowest)
    return (
        f"{bridge_id} is {condition} (lowest rating {overall}, from {parts}). Based on how bridges in this "
        f"dataset moved between ratings historically, the chance it enters Poor within {horizon} years is "
        f"about {_fmt_pct(risk)} (90% interval {_fmt_pct(interval[0])}-{_fmt_pct(interval[1])})."
    )


@lru_cache(maxsize=64)
def _predict_all_cached(horizon: int, as_of_year: int, config: ModelConfig) -> tuple[dict, ...]:
    model = fit_model(as_of_year, config)
    cal = calibration(as_of_year, config)
    inv = dl.load_inventory()
    results = [_predict_one(bid, horizon, as_of_year, model, inv.loc[bid], cal) for bid in inv.index]
    # Relative ranking among Fair bridges at this horizon (no fixed threshold).
    fair = sorted(
        (r for r in results if r.get("eligible_for_preventive") and r["risk_probability"] is not None),
        key=lambda r: (-r["risk_probability"], r["bridge_id"]),
    )
    n = len(fair)
    for rank, r in enumerate(fair, start=1):
        r["risk_rank_among_fair"] = rank
        r["risk_percentile_among_fair"] = round(100.0 * (n - rank) / max(n - 1, 1), 1)
        r["elevated_risk"] = rank <= math.ceil(n / 4)
    for r in results:
        r.setdefault("risk_rank_among_fair", None)
        r.setdefault("risk_percentile_among_fair", None)
        r.setdefault("elevated_risk", False)
    results.sort(
        key=lambda r: (
            r["risk_probability"] is None,
            bool(r.get("already_poor")),
            -(r["risk_probability"] or 0.0),
            r["bridge_id"],
        )
    )
    return tuple(dl.to_jsonable(r) for r in results)


# ---------------------------------------------------------------------------
# Public API (integration contract)
# ---------------------------------------------------------------------------


def predict_all_bridges(years: int = 5, as_of_year: int = dl.CURRENT_NBI_YEAR) -> list[dict]:
    """Risk of entering Poor within ``years`` for every bridge, as of ``as_of_year``.

    Sorted: bridges with a prediction first, not-yet-Poor before Poor, then by
    risk (highest first). ``risk_probability`` is in [0, 1]. Fair bridges get
    ``risk_rank_among_fair`` and ``elevated_risk`` (top quarter of Fair
    bridges at this horizon). Poor bridges have risk 1 and
    ``eligible_for_preventive: false``.
    """
    horizon = _validate_horizon(years)
    as_of = int(as_of_year)
    return copy.deepcopy(list(_predict_all_cached(horizon, as_of, DEFAULT_CONFIG)))


def predict_risk(bridge_id: str, years: int = 5, as_of_year: int = dl.CURRENT_NBI_YEAR) -> dict:
    """Probability that one bridge enters Poor at least once within ``years``.

    Accepts the structure number or the report form (``A-13-025 0FJ``).
    Unknown ids return a dict with ``error`` and ``risk_probability: None``.
    """
    horizon = _validate_horizon(years)
    resolved, candidates = dl.resolve_bridge_id(bridge_id)
    if resolved is None:
        msg = "Unknown bridge id" if not candidates else "Ambiguous bridge id; matches several bridges"
        return dl.to_jsonable(
            {
                "bridge_id": bridge_id,
                "error": msg,
                "candidates": candidates,
                "risk_probability": None,
                "warnings": [msg],
            }
        )
    for record in _predict_all_cached(horizon, int(as_of_year), DEFAULT_CONFIG):
        if record["bridge_id"] == resolved:
            return copy.deepcopy(record)
    raise RuntimeError(f"Prediction missing for {resolved}")  # pragma: no cover


def predict_top_risks(
    years: int = 5,
    as_of_year: int = dl.CURRENT_NBI_YEAR,
    top_n: int = 15,
    condition: str | None = "Fair",
) -> dict:
    """Compact ranking for an LLM tool call (a few KB instead of ~700 KB).

    ``condition``: ``"Fair"`` (default, the preventive-maintenance pool),
    ``"Good"``, ``"Poor"`` or ``None`` for all bridges.
    """
    recs = predict_all_bridges(years=years, as_of_year=as_of_year)
    if condition:
        recs = [r for r in recs if r.get("current_condition") == condition]
    recs = [r for r in recs if r.get("risk_probability") is not None]
    top_n = max(1, int(top_n))
    rows = [
        {
            "bridge_id": r["bridge_id"],
            "bdept_no": r["bdept_no"],
            "town": r["town"],
            "current_rating": r["current_rating"],
            "component_ratings": {k: v for k, v in r["component_ratings"].items() if v is not None},
            "risk_probability": round(r["risk_probability"], 3),
            "risk_interval_90": [round(x, 3) for x in r["risk_interval_90"]],
            "rank_among_fair": r.get("risk_rank_among_fair"),
            "historical_rating_change": r.get("historical_rating_change"),
            "warnings": r.get("warnings", []),
        }
        for r in recs[:top_n]
    ]
    return dl.to_jsonable(
        {
            "as_of_year": int(as_of_year),
            "horizon_years": int(years),
            "condition_filter": condition,
            "bridges_in_pool": len(recs),
            "returned": len(rows),
            "model": DEFAULT_CONFIG.name,
            "bridges": rows,
            "note": "risk_probability = calibrated chance of entering Poor (lowest component rating <= 4) at least once "
            "within the horizon. Scenario estimate from historical rating changes, not a guarantee.",
        }
    )


def predict_with_config(
    bridge_ids: list[str], years: int, as_of_year: int, config: ModelConfig, calibrate: bool = False
) -> dict[str, dict]:
    """Predictions for specific bridges under a given config (used by backtests).

    ``calibrate=True`` applies the hazard scale fitted on windows completed by
    ``as_of_year`` (the same rule as ``predict_risk``).
    """
    horizon = _validate_horizon(years)
    model = fit_model(int(as_of_year), config)
    cal = calibration(int(as_of_year), config) if calibrate else None
    inv = dl.load_inventory()
    return {
        bid: dl.to_jsonable(_predict_one(bid, horizon, int(as_of_year), model, inv.loc[bid], cal))
        for bid in bridge_ids
    }


def model_card(as_of_year: int = dl.CURRENT_NBI_YEAR) -> dict:
    """Plain-language description of the model, its data and its limits."""
    model = fit_model(int(as_of_year), DEFAULT_CONFIG)
    cfg = DEFAULT_CONFIG
    return dl.to_jsonable(
        {
            "model": cfg.name,
            "config": asdict(cfg),
            "train_years": [cfg.train_start_year, int(as_of_year)],
            "training_bridge_year_pairs": model.n_bridge_year_pairs,
            "training_component_transitions": model.n_unit_transitions,
            "training_bridges": model.n_bridges,
            "calibration": calibration(int(as_of_year), DEFAULT_CONFIG),
            "model_selection": "Component-level pooled chain chosen on pre-2015 validation windows "
            "(2005-2015, 2008-2015, 2010-2015) over a lowest-rating chain and age-adjusted variants; "
            "2015-2025 outcomes were not used to choose it.",
            "target": "Probability that the FHWA overall condition (lowest of Items 58, 59, 60, 62) is recorded as Poor (<= 4) at least once within the horizon.",
            "assumptions": [
                "Annual NBI-year transitions; only records exactly one year apart are used.",
                "Components evolve independently given their current ratings (component model).",
                "Transition rates are the same for all bridges and years in the training window (time-homogeneous).",
                "Historical maintenance and repair patterns continue (improvements are part of the observed transitions).",
            ],
            "limitations": [
                "About half of annual NBI records repeat the previous inspection (Item 90 unchanged), so many 'no change' years are not new inspections.",
                "The history only covers bridges still in the 2025 inventory (survivorship/selection bias).",
                "Predicts recorded condition ratings, not structural failure or collapse.",
                "Does not estimate what would happen without maintenance, or the effect of a specific repair.",
                "Small sample (200 bridges); intervals reflect parameter uncertainty only, not model error.",
            ],
        }
    )


def clear_caches() -> None:
    fit_model.cache_clear()
    calibration.cache_clear()
    _predict_all_cached.cache_clear()


if __name__ == "__main__":
    import json

    print(json.dumps(model_card(), indent=2))
    top = predict_top_risks(years=5, top_n=10)
    print(f"\nTop {top['returned']} of {top['bridges_in_pool']} Fair bridges by 5-year risk (as of {top['as_of_year']}):")
    for r in top["bridges"]:
        lo, hi = r["risk_interval_90"]
        print(f"  {r['rank_among_fair']:3d}. {r['bridge_id']} {r['bdept_no']} {r['town']:<12s} rating {r['current_rating']} "
              f"{r['component_ratings']}  risk {r['risk_probability']:.1%} ({lo:.0%}-{hi:.0%})")
