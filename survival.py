"""Survival analysis of time to Poor for Tipping Point AI (plan P2: "Advanced survival analysis").

The backtest asks a yes/no question at one horizon. This module asks *when*:
for the bridges that were Fair in an origin year, how many years passed
before their first Poor record?

1. Kaplan-Meier estimate of the share not yet Poor after 1, 2, ... years,
   with Greenwood 95% intervals on the log(-log) scale, for the whole cohort
   and by starting rating (5 or 6), plus a log-rank test of 5 against 6.
2. A year-by-year check of the model. Predictions made with data up to the
   origin year give every bridge a cumulative risk curve, hence a hazard for
   each year. Summed over the bridges still at risk in each year, the hazards
   give the expected number of first-Poor events, which is compared with the
   observed number (one-sample log-rank test in discrete time). The mean
   predicted cumulative risk is reported next to the Kaplan-Meier curve.

Rules (fixed before any result was looked at):

* Cohort: a rated NBI record in the origin year with FHWA condition Fair, as
  in the backtest.
* Event: the first rated record in (origin, end] whose lowest rating is <= 4,
  at its NBI year minus the origin year.
* Censoring: otherwise follow-up ends at the last rated record, or at the last
  record before the first gap longer than ``max_gap`` years (2, as in the
  backtest). A Poor record after such a gap is not counted, because the first
  Poor year inside the gap is unknown.

Leakage control: model curves come from ``prediction.predict_with_config``
as of the origin year, so only records up to that year are used. Outcomes are
read only from (origin, end].
"""

from __future__ import annotations

import copy
import math
from functools import lru_cache
from statistics import NormalDist
from typing import Any, Sequence

import numpy as np

import backtest as bt
import data_loader as dl
import prediction as pr

Z95 = NormalDist().inv_cdf(0.975)
PLAN_HORIZONS = (1, 3, 5, 10, 15, 20)  # the plan's 1/3/5/10-year horizons, plus longer ones when follow-up allows

#: Probability models checked against the observed times. The calibrated
#: component model is the product; the other two are the same comparisons as
#: in the backtest (before calibration, and the plain lowest-rating chain).
MODELS: dict[str, tuple[pr.ModelConfig, bool, str]] = {
    "tipping_point_model": (pr.DEFAULT_CONFIG, True, "Tipping Point model (calibrated)"),
    "tipping_point_model_raw": (pr.DEFAULT_CONFIG, False, "Tipping Point model before calibration"),
    "markov_rating_only": (pr.RATING_ONLY_CONFIG, False, "Lowest-rating Markov chain (uncalibrated)"),
}
GROUPS = {"all": None, "rating_5": 5, "rating_6": 6}


# ---------------------------------------------------------------------------
# Estimators (NumPy; tests cross-check them against SciPy and a textbook example)
# ---------------------------------------------------------------------------


def _loglog_interval(survival: float, greenwood: float, z: float = Z95) -> list[float] | None:
    """Greenwood interval on the log(-log) scale ("exponential Greenwood").

    ``None`` before the first event (survival 1) or after everyone had one
    (survival 0): the formula gives no interval there, and a zero-width one
    would look certain.
    """
    if survival >= 1.0 or survival <= 0.0 or not math.isfinite(greenwood):
        return None
    se = math.sqrt(greenwood) / abs(math.log(survival))
    return [survival ** math.exp(z * se), survival ** math.exp(-z * se)]


def kaplan_meier(durations: Sequence[int], events: Sequence[bool], max_time: int | None = None) -> list[dict[str, Any]]:
    """Kaplan-Meier table at every whole year 1..max_time.

    ``durations`` are whole years from the origin to the event or to
    censoring, and ``events`` marks the events. A bridge censored at year t
    counts as at risk in year t, because it was seen not Poor that year.
    """
    d = np.asarray(durations, dtype=int)
    e = np.asarray(events, dtype=bool)
    if d.shape != e.shape:
        raise ValueError("durations and events must have the same length")
    if len(d) and d.min() < 0:
        raise ValueError("durations must be >= 0")
    if max_time is None:
        max_time = int(d.max()) if len(d) else 0
    survival, greenwood = 1.0, 0.0
    rows = []
    for t in range(1, int(max_time) + 1):
        at_risk = int((d >= t).sum())
        events_t = int(((d == t) & e).sum())
        censored_t = int(((d == t) & ~e).sum())
        if at_risk and events_t:
            survival *= 1.0 - events_t / at_risk
            greenwood = greenwood + events_t / (at_risk * (at_risk - events_t)) if at_risk > events_t else math.inf
        ci = _loglog_interval(survival, greenwood)
        rows.append(
            {
                "years": t,
                "at_risk": at_risk,
                "events": events_t,
                "censored": censored_t,
                "survival": survival,
                "survival_ci_95": ci,
                "cumulative_incidence": 1.0 - survival,
                "cumulative_incidence_ci_95": None if ci is None else [1.0 - ci[1], 1.0 - ci[0]],
            }
        )
    return rows


def _fmt_ci(ci: list[float] | None, pct: bool = False) -> str:
    if ci is None:
        return "no interval before the first event"
    if pct:
        return f"95% CI {100.0 * ci[0]:.1f}%-{100.0 * ci[1]:.1f}%"
    return f"{ci[0]:.3f}-{ci[1]:.3f}"


def logrank_test(durations: Sequence[int], events: Sequence[bool], groups: Sequence[Any]) -> dict[str, Any]:
    """Two-group log-rank test (hypergeometric variance; tied years handled exactly)."""
    d = np.asarray(durations, dtype=int)
    e = np.asarray(events, dtype=bool)
    g = np.asarray([str(x) for x in groups], dtype=object)
    labels = sorted(set(g.tolist()))
    if len(labels) != 2:
        raise ValueError("logrank_test needs exactly two groups")
    in_a = g == labels[0]
    observed_a, expected_a, variance = 0, 0.0, 0.0
    for t in np.unique(d[e]):
        at_risk = d >= t
        n = int(at_risk.sum())
        n_a = int((at_risk & in_a).sum())
        died = (d == t) & e
        k = int(died.sum())
        observed_a += int((died & in_a).sum())
        expected_a += k * n_a / n
        if n > 1:
            variance += k * (n_a / n) * (1.0 - n_a / n) * (n - k) / (n - 1)
    total = int(e.sum())
    chi_square = (observed_a - expected_a) ** 2 / variance if variance > 0 else None
    return {
        "groups": labels,
        "observed": {labels[0]: observed_a, labels[1]: total - observed_a},
        "expected": {labels[0]: expected_a, labels[1]: total - expected_a},
        "chi_square": chi_square,
        "degrees_of_freedom": 1,
        "p_value": None if chi_square is None else math.erfc(math.sqrt(chi_square / 2.0)),
    }


def _byar_interval(observed: int, expected: float, z: float = Z95) -> list[float]:
    """Byar's approximation to the exact Poisson 95% interval of observed / expected."""
    o = int(observed)
    lower = 0.0 if o == 0 else o * (1.0 - 1.0 / (9 * o) - z / (3.0 * math.sqrt(o))) ** 3
    upper = (o + 1) * (1.0 - 1.0 / (9 * (o + 1)) + z / (3.0 * math.sqrt(o + 1))) ** 3
    return [lower / expected, upper / expected]


def hazards_from_cumulative(cumulative: Any) -> np.ndarray:
    """Yearly hazards from cumulative risk curves: h(k) = 1 - S(k) / S(k - 1), one row per bridge."""
    risk = np.clip(np.atleast_2d(np.asarray(cumulative, dtype=float)), 0.0, 1.0)
    surv = 1.0 - risk
    prev = np.hstack([np.ones((surv.shape[0], 1)), surv[:, :-1]])
    with np.errstate(divide="ignore", invalid="ignore"):
        h = np.where(prev > 0, 1.0 - surv / prev, 1.0)
    return np.clip(h, 0.0, 1.0)


def observed_vs_expected(cumulative: Any, durations: Sequence[int], events: Sequence[bool]) -> dict[str, Any]:
    """Compare observed first-Poor events with a model's predictions, year by year.

    ``cumulative[i][k - 1]`` is the predicted probability that bridge i has
    entered Poor by year k. Each bridge adds its hazard for every year it was
    at risk (years 1..duration), which gives the expected count E. Under a
    correct model, O - E has variance sum h(1 - h) over the same bridge-years
    (one-sample log-rank test in discrete time).
    """
    h = hazards_from_cumulative(cumulative)
    d = np.asarray(durations, dtype=int)
    e = np.asarray(events, dtype=bool)
    if h.shape[0] != len(d) or d.shape != e.shape:
        raise ValueError("cumulative, durations and events must describe the same bridges")
    n_years = h.shape[1]
    if len(d) and d.max() > n_years:
        raise ValueError("a duration is longer than the risk curves")
    years = np.arange(1, n_years + 1)
    at_risk = d[:, None] >= years[None, :]
    expected_by_year = (h * at_risk).sum(axis=0)
    observed_by_year = np.array([int(((d == k) & e).sum()) for k in years])
    variance = float((h * (1.0 - h) * at_risk).sum())
    observed = int(observed_by_year.sum())
    expected = float(expected_by_year.sum())
    z = (observed - expected) / math.sqrt(variance) if variance > 0 else None
    return {
        "observed_events": observed,
        "expected_events": expected,
        "observed_to_expected": observed / expected if expected > 0 else None,
        "observed_to_expected_ci_95": _byar_interval(observed, expected) if expected > 0 else None,
        "z": z,
        "p_value": None if z is None else math.erfc(abs(z) / math.sqrt(2.0)),
        "by_year": [
            {
                "years": int(k),
                "at_risk": int(at_risk[:, k - 1].sum()),
                "observed": int(observed_by_year[k - 1]),
                "expected": float(expected_by_year[k - 1]),
                "observed_cumulative": int(observed_by_year[:k].sum()),
                "expected_cumulative": float(expected_by_year[:k].sum()),
            }
            for k in years
        ],
    }


# ---------------------------------------------------------------------------
# Time to Poor from the rating history
# ---------------------------------------------------------------------------


def _validate_years(origin_year: Any, end_year: Any) -> tuple[int, int]:
    origin, end = int(origin_year), int(end_year)
    if not dl.RELIABLE_HISTORY_START_YEAR < origin < end <= dl.CURRENT_NBI_YEAR:
        raise ValueError(
            f"Need {dl.RELIABLE_HISTORY_START_YEAR} < origin_year < end_year <= {dl.CURRENT_NBI_YEAR}; "
            f"got {origin} and {end}"
        )
    if end - origin > pr.MAX_HORIZON:
        raise ValueError(f"Follow-up longer than {pr.MAX_HORIZON} years is not supported")
    return origin, end


def time_to_poor(
    origin_year: int, end_year: int = dl.CURRENT_NBI_YEAR, max_gap: int = bt.DEFAULT_MAX_GAP
) -> list[dict[str, Any]]:
    """Years from ``origin_year`` to the first Poor record, for every bridge that was Fair that year."""
    origin, end = _validate_years(origin_year, end_year)
    hist = dl.load_history()
    now = hist[(hist["year"] == origin) & hist["rated"]]
    fair = now[now["condition"] == "Fair"].sort_values("bridge_id")
    rows = []
    for bid, rating_now in zip(fair["bridge_id"], fair["overall_rating"]):
        follow = dl.history_for(bid, end)
        follow = follow[follow["rated"] & (follow["year"] > origin)]
        last, status, poor_year = origin, None, None
        poor_after_gap = False
        for year, rating in zip(follow["year"], follow["overall_rating"]):
            year, rating = int(year), int(rating)
            if year - last > max_gap:
                status = "censored_gap"
                later = follow[follow["year"] >= year]
                poor_after_gap = bool((later["overall_rating"] <= dl.POOR_MAX_RATING).any())
                break
            if rating <= dl.POOR_MAX_RATING:
                status, poor_year = "entered_poor", year
                break
            last = year
        if status is None:
            if last == end:
                status = "not_poor_through_end"
            elif last == origin:
                status = "censored_no_follow_up"
            else:
                status = "censored_record_end"
        stop = poor_year if poor_year is not None else last
        rows.append(
            {
                "bridge_id": bid,
                "rating_at_origin": int(rating_now),
                "event": poor_year is not None,
                "duration_years": int(stop - origin),
                "first_poor_year": poor_year,
                "follow_up_end_year": int(stop),
                "status": status,
                "poor_record_after_gap": poor_after_gap,
            }
        )
    return rows


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------


def _plan_horizons(max_years: int) -> list[int]:
    out = [h for h in PLAN_HORIZONS if h <= max_years]
    if max_years not in out:
        out.append(max_years)
    return out


def _pct(x: float) -> str:
    return f"{100.0 * x:.1f}%"


def _fmt_p(p: float | None) -> str:
    return "undefined" if p is None else f"{p:.2g}"


@lru_cache(maxsize=16)
def _survival_cached(origin: int, end: int, max_gap: int) -> dict:
    rows = time_to_poor(origin, end, max_gap)
    years = end - origin
    followed = [r for r in rows if r["duration_years"] >= 1]
    ids = [r["bridge_id"] for r in followed]
    warnings: list[str] = []

    # Model curves, each made with data up to the origin year only.
    curves: dict[str, dict[str, list[float]]] = {}
    for name, (config, calibrate, _label) in MODELS.items():
        preds = pr.predict_with_config(ids, years, origin, config, calibrate=calibrate) if ids else {}
        curves[name] = {b: [float(pt["probability"]) for pt in preds[b]["risk_curve"]] for b in ids}
    cal = pr.calibration(origin, pr.DEFAULT_CONFIG)

    groups: dict[str, Any] = {}
    for gname, rating in GROUPS.items():
        members = [r for r in followed if rating is None or r["rating_at_origin"] == rating]
        if not members:
            continue
        dur = [r["duration_years"] for r in members]
        ev = [r["event"] for r in members]
        km = kaplan_meier(dur, ev, years)
        checks, means = {}, {}
        for name in MODELS:
            matrix = np.array([curves[name][r["bridge_id"]] for r in members])
            checks[name] = observed_vs_expected(matrix, dur, ev)
            means[name] = matrix.mean(axis=0)
        for row in km:
            row["predicted_cumulative_risk"] = {name: float(means[name][row["years"] - 1]) for name in MODELS}
        groups[gname] = {
            "starting_rating": rating,
            "bridges": len(members),
            "events": int(sum(ev)),
            "censored_before_end": sum(1 for r in members if not r["event"] and r["follow_up_end_year"] < end),
            "curve": km,
            "model_check": checks,
        }

    logrank = None
    pair = [r for r in followed if r["rating_at_origin"] in (5, 6)]
    if {r["rating_at_origin"] for r in pair} == {5, 6} and any(r["event"] for r in pair):
        logrank = logrank_test(
            [r["duration_years"] for r in pair], [r["event"] for r in pair], [f"rating_{r['rating_at_origin']}" for r in pair]
        )

    statuses: dict[str, int] = {}
    for r in rows:
        statuses[r["status"]] = statuses.get(r["status"], 0) + 1
    cohort = {
        "fair_in_origin_year": len(rows),
        "with_follow_up": len(followed),
        "events": sum(1 for r in rows if r["event"]),
        "status_counts": statuses,
        "poor_record_after_long_gap": sum(1 for r in rows if r["poor_record_after_gap"]),
    }

    # Findings, generated from the numbers (never hard-coded).
    findings: list[str] = []
    if "all" in groups:
        g = groups["all"]
        last = g["curve"][-1]
        findings.append(
            f"{cohort['fair_in_origin_year']} bridges were Fair in {origin}. Kaplan-Meier share with a Poor record "
            f"within {years} years: {_pct(last['cumulative_incidence'])} "
            f"({_fmt_ci(last['cumulative_incidence_ci_95'], pct=True)}); "
            f"{g['events']} events, {g['censored_before_end']} bridge(s) censored before {end}."
        )
        if logrank is not None:
            parts = []
            for key in ("rating_5", "rating_6"):
                gg = groups[key]
                parts.append(
                    f"starting at {key.replace('_', ' ')}: {_pct(gg['curve'][-1]['cumulative_incidence'])} "
                    f"({gg['events']} of {gg['bridges']})"
                )
            if logrank["chi_square"] is None:
                test_text = "The log-rank test is undefined here (zero variance)."
            else:
                test_text = (
                    f"Log-rank test of the two curves: chi-square {logrank['chi_square']:.1f}, "
                    f"p = {_fmt_p(logrank['p_value'])}."
                )
            findings.append(f"Within {years} years, " + "; ".join(parts) + ". " + test_text)
        for name, (_c, _cal, label) in MODELS.items():
            chk = g["model_check"][name]
            if chk["observed_to_expected"] is None:
                continue
            lo, hi = chk["observed_to_expected_ci_95"]
            findings.append(
                f"{label}, data up to {origin}: {chk['expected_events']:.1f} first-Poor events expected among the "
                f"bridges still at risk, {chk['observed_events']} observed (O/E {chk['observed_to_expected']:.2f}, "
                f"95% CI {lo:.2f}-{hi:.2f}; p = {_fmt_p(chk['p_value'])})."
            )

    warnings.append(
        "Selection bias: the history only contains bridges still in the 2025 inventory, so bridges removed or "
        "replaced earlier are missing. Censoring cannot correct for that."
    )
    censored = sum(1 for r in followed if not r["event"] and r["follow_up_end_year"] < end)
    if censored <= max(1, len(followed) // 20):
        warnings.append(
            f"Only {censored} of {len(followed)} bridges left follow-up before {end}, so the Kaplan-Meier estimate is "
            "close to the plain share. The added value here is the timing, not the censoring correction."
        )
    if cohort["poor_record_after_long_gap"]:
        warnings.append(
            f"{cohort['poor_record_after_long_gap']} bridge(s) have a Poor record only after a gap longer than "
            f"{max_gap} years; they are censored before the gap, whereas the backtest counts them as events."
        )
    if cal.get("hazard_scale") is None:
        warnings.append(f"No calibration window had finished by {origin}; the calibrated model equals the raw one.")
    if origin < 2015:
        warnings.append(
            "The model was chosen on the 2005-2015, 2008-2015 and 2010-2015 windows, so outcomes up to 2015 are not "
            "independent of that choice."
        )
    warnings.append(
        "About half of annual records repeat the previous inspection, so a first Poor year can lag the inspection "
        "that found it by a year."
    )

    return dl.to_jsonable(
        {
            "origin_year": origin,
            "end_year": end,
            "max_follow_up_years": years,
            "plan_horizons": _plan_horizons(years),
            "cohort": cohort,
            "findings": findings,
            "groups": groups,
            "logrank_rating_5_vs_6": logrank,
            "models": {
                name: {
                    "label": label,
                    "config": config.name,
                    "calibrated": calibrate,
                    "hazard_scale": cal.get("hazard_scale") if calibrate else None,
                    "trained_on_years": [config.train_start_year, origin],
                }
                for name, (config, calibrate, label) in MODELS.items()
            },
            "rules": {
                "cohort": f"Rated NBI record in {origin} with FHWA condition Fair (lowest of Items 58/59/60/62 = 5 or 6).",
                "event": f"First rated record in {origin + 1}-{end} with lowest rating <= {dl.POOR_MAX_RATING}; "
                "time = its NBI year minus the origin year.",
                "censoring": f"Otherwise follow-up ends at the last rated record, or before the first gap longer than "
                f"{max_gap} years between rated records.",
                "kaplan_meier": "Product-limit estimate at whole years; 95% intervals from Greenwood's formula on the "
                "log(-log) scale.",
                "logrank": "Two-group log-rank test with the hypergeometric variance; ties at the same year handled exactly.",
                "model_check": "Each bridge's predicted cumulative risk curve (data up to the origin year) gives yearly "
                "hazards h = 1 - S(k)/S(k-1). E sums them over the years each bridge was at risk; "
                "z = (O - E)/sqrt(sum h(1 - h)). O/E interval: Byar's approximation to the exact Poisson interval.",
            },
            "bridges": [
                {
                    **r,
                    "predicted_risk_by_end": curves["tipping_point_model"][r["bridge_id"]][-1]
                    if r["bridge_id"] in curves["tipping_point_model"]
                    else None,
                }
                for r in rows
            ],
            "warnings": warnings,
        }
    )


def survival_analysis(
    origin_year: int = 2015, end_year: int = dl.CURRENT_NBI_YEAR, max_gap: int = bt.DEFAULT_MAX_GAP
) -> dict:
    """Time to Poor for the bridges that were Fair in ``origin_year``, and a check of the model's risk curves.

    Returns Kaplan-Meier curves by year (whole cohort, starting rating 5,
    starting rating 6) with the mean predicted cumulative risk of each model,
    a log-rank test of rating 5 against 6, observed against expected events
    for each model, per-bridge times and generated findings.
    """
    origin, end = _validate_years(origin_year, end_year)
    return copy.deepcopy(_survival_cached(origin, end, int(max_gap)))


def survival_summary(origin_year: int = 2015, end_year: int = dl.CURRENT_NBI_YEAR) -> dict:
    """Compact time-to-Poor results for an LLM tool call (about 3 KB)."""
    res = survival_analysis(origin_year, end_year)

    def at(group: str, years: int) -> dict:
        row = res["groups"][group]["curve"][years - 1]
        ci = row["cumulative_incidence_ci_95"]
        return {
            "observed": round(row["cumulative_incidence"], 3),
            "ci_95": None if ci is None else [round(x, 3) for x in ci],
            "model": round(row["predicted_cumulative_risk"]["tipping_point_model"], 3),
            "at_risk": row["at_risk"],
        }

    share = [{"years": h, **{g: at(g, h) for g in res["groups"]}} for h in res["plan_horizons"]]
    checks = {}
    if "all" in res["groups"]:
        for name, chk in res["groups"]["all"]["model_check"].items():
            checks[name] = {
                "observed_events": chk["observed_events"],
                "expected_events": None if chk["expected_events"] is None else round(chk["expected_events"], 2),
                "observed_to_expected": None if chk["observed_to_expected"] is None else round(chk["observed_to_expected"], 3),
                "observed_to_expected_ci_95": None
                if chk["observed_to_expected_ci_95"] is None
                else [round(x, 3) for x in chk["observed_to_expected_ci_95"]],
                "p_value": None if chk["p_value"] is None else float(f"{chk['p_value']:.3g}"),
            }
    lr = res["logrank_rating_5_vs_6"]
    return dl.to_jsonable(
        {
            "origin_year": res["origin_year"],
            "end_year": res["end_year"],
            "cohort": {k: v for k, v in res["cohort"].items() if k != "status_counts"},
            "share_entered_poor": share,
            "rating_5_vs_6_logrank": None
            if lr is None or lr["chi_square"] is None
            else {"chi_square": round(lr["chi_square"], 2), "p_value": float(f"{lr['p_value']:.3g}")},
            "model_check": checks,
            "findings": res["findings"],
            "note": "share_entered_poor: Kaplan-Meier share of the origin-year Fair bridges with a Poor record within "
            "the given years ('observed', 95% CI), and the model's mean predicted risk made with data up to the "
            "origin year ('model'). O/E below 1 means the model expected more events than happened.",
        }
    )


def survival_by_origin(
    origins: tuple[int, ...] = (2005, 2010, 2015, 2020), end_year: int = dl.CURRENT_NBI_YEAR
) -> list[dict]:
    """Observed against expected events for several origin years, each with its own model."""
    out = []
    for origin in origins:
        res = survival_analysis(origin, end_year)
        g = res["groups"].get("all")
        if g is None:
            continue
        last = g["curve"][-1]
        out.append(
            {
                "origin_year": origin,
                "end_year": res["end_year"],
                "years": res["max_follow_up_years"],
                "bridges": g["bridges"],
                "events": g["events"],
                "censored_before_end": g["censored_before_end"],
                "kaplan_meier_cumulative": last["cumulative_incidence"],
                "kaplan_meier_ci_95": last["cumulative_incidence_ci_95"],
                "hazard_scale": res["models"]["tipping_point_model"]["hazard_scale"],
                "models": {
                    name: {
                        "expected_events": chk["expected_events"],
                        "observed_to_expected": chk["observed_to_expected"],
                        "observed_to_expected_ci_95": chk["observed_to_expected_ci_95"],
                        "p_value": chk["p_value"],
                        "mean_predicted_cumulative": last["predicted_cumulative_risk"][name],
                    }
                    for name, chk in g["model_check"].items()
                },
                "logrank_rating_5_vs_6_p": None
                if res["logrank_rating_5_vs_6"] is None
                else res["logrank_rating_5_vs_6"]["p_value"],
            }
        )
    return dl.to_jsonable(out)


def clear_caches() -> None:
    _survival_cached.cache_clear()


def _print_report(origin_year: int = 2015, end_year: int = dl.CURRENT_NBI_YEAR) -> None:
    res = survival_analysis(origin_year, end_year)
    c = res["cohort"]
    print(f"Time to Poor: bridges Fair in {res['origin_year']}, followed to {res['end_year']}")
    print(f"  cohort {c['fair_in_origin_year']}, with follow-up {c['with_follow_up']}, events {c['events']}, "
          f"status {c['status_counts']}, Poor only after a long gap {c['poor_record_after_long_gap']}")
    print(f"  {'yr':>3s} {'at risk':>7s} {'ev':>3s} {'cens':>4s}  {'KM cum. (95% CI)':22s} "
          f"{'model':>6s} {'raw':>6s} {'rating':>6s}   {'O':>3s} {'E model':>8s} {'E raw':>6s}")
    g = res["groups"]["all"]
    chk_cal = g["model_check"]["tipping_point_model"]["by_year"]
    chk_raw = g["model_check"]["tipping_point_model_raw"]["by_year"]
    for row, a, b in zip(g["curve"], chk_cal, chk_raw):
        p = row["predicted_cumulative_risk"]
        print(f"  {row['years']:3d} {row['at_risk']:7d} {row['events']:3d} {row['censored']:4d}  "
              f"{row['cumulative_incidence']:6.3f} ({_fmt_ci(row['cumulative_incidence_ci_95'])})   "
              f"{p['tipping_point_model']:6.3f} {p['tipping_point_model_raw']:6.3f} {p['markov_rating_only']:6.3f}   "
              f"{a['observed_cumulative']:3d} {a['expected_cumulative']:8.1f} {b['expected_cumulative']:6.1f}")
    for key in ("rating_5", "rating_6"):
        gg = res["groups"].get(key)
        if gg is None:
            continue
        cells = []
        for h in res["plan_horizons"]:
            row = gg["curve"][h - 1]
            cells.append(f"{h}y {row['cumulative_incidence']:.3f} (model {row['predicted_cumulative_risk']['tipping_point_model']:.3f})")
        print(f"  {key}: n={gg['bridges']} events={gg['events']} | " + " | ".join(cells))
        for name in MODELS:
            chk = gg["model_check"][name]
            if chk["observed_to_expected"] is not None:
                print(f"      {name:24s} O={chk['observed_events']:3d} E={chk['expected_events']:6.1f} "
                      f"O/E={chk['observed_to_expected']:.2f} ({chk['observed_to_expected_ci_95'][0]:.2f}-"
                      f"{chk['observed_to_expected_ci_95'][1]:.2f}) p={_fmt_p(chk['p_value'])}")
    for line in res["findings"]:
        print("  " + line)
    print()
    print("Observed vs expected first-Poor events by origin year (each model trained up to its origin):")
    for w in survival_by_origin(end_year=end_year):
        cells = []
        for name, m in w["models"].items():
            lo, hi = m["observed_to_expected_ci_95"]
            cells.append(f"{name} E={m['expected_events']:.1f} O/E={m['observed_to_expected']:.2f} ({lo:.2f}-{hi:.2f}) "
                         f"p={_fmt_p(m['p_value'])} meanF={m['mean_predicted_cumulative']:.3f}")
        lr_p = w["logrank_rating_5_vs_6_p"]
        print(f"  {w['origin_year']}->{w['end_year']} ({w['years']}y): n={w['bridges']} O={w['events']} "
              f"cens={w['censored_before_end']} KM={w['kaplan_meier_cumulative']:.3f} ({_fmt_ci(w['kaplan_meier_ci_95'])}) "
              f"lambda={w['hazard_scale']} logrank5v6 p={'-' if lr_p is None else format(lr_p, '.3g')}")
        for cell in cells:
            print("      " + cell)


if __name__ == "__main__":
    _print_report()
