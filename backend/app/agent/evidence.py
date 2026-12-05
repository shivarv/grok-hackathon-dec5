"""Inspection-report evidence retrieval for one bridge.

Public entry point: ``retrieve_evidence(bridge_id, query=None, max_results=5)``.

How it works
------------
* The data folder is the ``bridge_data_dir`` setting (env ``BRIDGE_DATA_DIR``,
  default ``backend/data/bridges``), the same folder the dashboard reads.
* Valid bridge IDs are the 200 ``STRUCTURE_NUMBER_008`` values in
  ``DERIVED_bridges.csv`` (read as strings, never as numbers).
* Inspection PDFs are read from three folders only:
  ``SIMULATED_inspection_reports``, ``SIMULATED_inspection_reports_prior`` and
  ``PUBLIC_inspection_reports``. Scanned duplicates, bid tabulations, town
  assessments, rules and templates are not searched.
* Each page is assigned to a bridge before it can be returned, so another
  bridge's report is never served:
    - SIMULATED files carry ``BR. DEPT. NO._BIN`` in the filename; the 9-character
      key (BR. DEPT. NO. + BIN) must match exactly one of the 200 bridges.
    - PUBLIC files are matched from their text, page by page. A page belongs to
      the BR. DEPT. NO. it mentions (pages that mention none inherit the previous
      page's; pages mentioning two are dropped). A BR. DEPT. NO. resolves to a
      bridge through its BIN when the text gives one, or through the BR. DEPT. NO.
      alone only when that is unique among the 200 bridges and no other BIN
      for it appears. One PDF can therefore hold pages for two bridges
      (the Pittsfield EPA file holds P-10-023 and P-10-055).
* Text is extracted with PyMuPDF once per PDF and cached as JSON in
  ``backend/data/cache/evidence/``. The cache stores the PDF's size and
  modification time and is re-extracted when either changes.
* Pages are ranked with keyword scoring (no embeddings, no LLM). Ties go to
  the newest inspection, then the lowest page number, then the filename.

Page numbers are 1-based, as a PDF viewer shows them.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import re
import threading
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pymupdf

BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = BACKEND_DIR / "data" / "bridges"
DEFAULT_CACHE_DIR = BACKEND_DIR / "data" / "cache"

# Folders searched, relative to the data dir: (folder, source_type, is_current).
REPORT_FOLDERS: tuple[tuple[str, str, bool], ...] = (
    ("docs/SIMULATED_inspection_reports", "SIMULATED", True),
    ("docs/SIMULATED_inspection_reports_prior", "SIMULATED", False),
    ("docs/PUBLIC_inspection_reports", "PUBLIC", True),
)

# Public reports for bridges outside the 200 (Plymouth, Brook Rd, P-13-011).
# The text rules would also drop them; listing them makes that explicit.
EXCLUDED_FILES = frozenset(
    {
        "plymouth_brook_rd_condition_assessment_2010.pdf",
        "plymouth_brook_rd_routine_2020-08-10.pdf",
    }
)

EXTRACTOR_VERSION = 1
SNIPPET_CHARS = 400
MAX_RESULTS_CAP = 20
MIN_PAGE_CHARS = 20  # pages with less text (image-only pages) are not searchable

# Words that mark the condition summary and deficiency pages, used when no query is given.
DEFAULT_TERMS = (
    "condition", "rating", "ratings", "deficiency", "deficiencies", "remarks",
    "deck", "superstructure", "substructure", "poor", "severe", "critical",
    "spall", "spalls", "crack", "cracking", "corrosion", "section", "loss",
    "rebar", "exposed", "scour", "urgency", "recommend", "recommendations",
)
DEFAULT_ANCHORS = ("CONDITION RATINGS", "DEFICIENCY SUMMARY", "REMARKS", "RECOMMENDATIONS")

STOPWORDS = frozenset(
    "a an and are as at be by for from has have in is it its of on or the this to "
    "was were what when where which with how why does do did any all bridge report "
    "reports inspection show me tell about there their".split()
)

# Header printed on every SIMULATED page; removed before scoring and snippets.
_WATERMARK_RE = re.compile(
    r"SYNTHETIC - NOT A REAL INSPECTION\s+SIMULATED report for the Agents for Owners "
    r"hackathon \([^)]*\)\.\s+Bridge identity and NBI ratings are real; findings and "
    r"narrative are synthetic\.\s+PAGE \d+\s*",
)
_SIM_FILENAME_RE = re.compile(
    r"^(?P<bdept>[A-Z]-\d{2}-\d{3})_(?P<bin>[0-9A-Z]{3})_(?P<town>.+)_"
    r"(?P<rtype>[a-z]+)_(?P<date>\d{4}-\d{2}-\d{2})\.pdf$"
)
# Structure number in report text, e.g. "A13024-0EF-MUN-NBI" or "B160524FEDOTNBI".
_SN_TEXT_RE = re.compile(r"\b([A-Z]\d{5})-?([0-9A-Z]{3})-?(?:MUN|DOT|MBT|MPA|MDC|DCR)-?(?:NBI|DES|\d{3})\b")
# BR. DEPT. NO. in report text, e.g. "A-13-024".
_BDEPT_TEXT_RE = re.compile(r"\b([A-Z])-(\d{2})-(\d{3})\b")
_DATE_TEXT_RE = re.compile(
    r"\b(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)[A-Z]*\.? (\d{1,2}), ?(\d{4})\b"
)
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _stem(token: str) -> str:
    """Very small suffix stripper so 'spalls'/'spalling'/'spalled' match 'spall'."""
    for suffix in ("ing", "ies", "es", "ed", "s"):
        if len(token) > len(suffix) + 2 and token.endswith(suffix):
            return token[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return token


def _tokens(text: str) -> list[str]:
    return [_stem(t) for t in _TOKEN_RE.findall(text.lower())]


def _clean(text: str) -> str:
    text = _WATERMARK_RE.sub(" ", text)
    return " ".join(text.split())


def _parse_text_date(text: str) -> str | None:
    dates = [
        datetime.strptime(f"{m[0]} {m[1]} {m[2]}", "%b %d %Y").date().isoformat()
        for m in _DATE_TEXT_RE.findall(text)
    ]
    if not dates:
        return None
    # The inspection date is printed in every page header, so it is the most common.
    return Counter(dates).most_common(1)[0][0]


@dataclass
class _Page:
    page: int  # 1-based
    text: str  # cleaned (watermark removed, whitespace collapsed)


@dataclass
class _Report:
    """The pages of one PDF that belong to one bridge."""

    bridge_id: str
    filename: str
    source_path: str  # relative to the data dir
    source_type: str
    report_type: str | None
    is_current: bool
    inspection_date: str | None
    pages: list[_Page] = field(default_factory=list)


class EvidenceIndex:
    """Maps inspection-report pages to bridges and searches them.

    One instance is created lazily for the default data folder. Tests build
    their own with a temporary data and cache folder.
    """

    def __init__(self, data_dir: Path | str = DEFAULT_DATA_DIR, cache_dir: Path | str = DEFAULT_CACHE_DIR):
        self.data_dir = Path(data_dir)
        self.cache_dir = Path(cache_dir) / "evidence"
        self.extractions = 0  # number of PDFs actually parsed by PyMuPDF (cache misses)
        self._lock = threading.Lock()
        self._bridge_ids: list[str] | None = None
        self._reports: dict[str, list[_Report]] | None = None
        self._build_warnings: list[str] = []

    # ---- bridges -------------------------------------------------------

    def bridge_ids(self) -> list[str]:
        if self._bridge_ids is None:
            path = self.data_dir / "DERIVED_bridges.csv"
            with path.open(newline="", encoding="utf-8") as fh:
                # csv.DictReader yields every value as str, so IDs keep any leading zeros.
                self._bridge_ids = [row["STRUCTURE_NUMBER_008"].strip() for row in csv.DictReader(fh)]
        return self._bridge_ids

    # ---- text extraction with cache -----------------------------------

    def _cache_file(self, rel_path: str) -> Path:
        digest = hashlib.sha1(rel_path.encode("utf-8")).hexdigest()[:12]
        return self.cache_dir / f"{Path(rel_path).stem}.{digest}.json"

    def page_texts(self, rel_path: str) -> list[_Page]:
        """Return cleaned per-page text of a PDF, from cache when the PDF is unchanged."""
        pdf = self.data_dir / rel_path
        stat = pdf.stat()
        cache_file = self._cache_file(rel_path)
        if cache_file.exists():
            try:
                cached = json.loads(cache_file.read_text(encoding="utf-8"))
                if (
                    cached.get("version") == EXTRACTOR_VERSION
                    and cached.get("source_path") == rel_path
                    and cached.get("size") == stat.st_size
                    and cached.get("mtime_ns") == stat.st_mtime_ns
                ):
                    return [_Page(p["page"], p["text"]) for p in cached["pages"]]
            except (OSError, ValueError, KeyError, TypeError):
                pass  # unreadable cache: extract again

        with pymupdf.open(pdf) as doc:
            # PyMuPDF numbers pages from 0; citations use 1-based numbers.
            pages = [_Page(i + 1, _clean(page.get_text())) for i, page in enumerate(doc)]
        self.extractions += 1

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": EXTRACTOR_VERSION,
            "source_path": rel_path,
            "size": stat.st_size,
            "mtime_ns": stat.st_mtime_ns,
            "pages": [{"page": p.page, "text": p.text} for p in pages],
        }
        tmp = cache_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, cache_file)
        return pages

    # ---- report-to-bridge matching ------------------------------------

    def _reports_by_bridge(self) -> dict[str, list[_Report]]:
        with self._lock:
            if self._reports is None:
                self._reports = self._build()
            return self._reports

    def _build(self) -> dict[str, list[_Report]]:
        ids = self.bridge_ids()
        by9 = {b[:9]: b for b in ids}
        by6: dict[str, list[str]] = defaultdict(list)
        for b in ids:
            by6[b[:6]].append(b)

        reports: dict[str, list[_Report]] = defaultdict(list)
        for folder, source_type, is_current in REPORT_FOLDERS:
            folder_path = self.data_dir / folder
            if not folder_path.is_dir():
                continue
            for pdf in sorted(folder_path.glob("*.pdf")):
                if pdf.name in EXCLUDED_FILES:
                    continue
                rel = pdf.relative_to(self.data_dir).as_posix()
                if source_type == "SIMULATED":
                    report = self._match_simulated(pdf.name, rel, is_current, by9)
                    if report is not None:
                        reports[report.bridge_id].append(report)
                else:
                    for report in self._match_public(pdf.name, rel, by9, by6):
                        reports[report.bridge_id].append(report)
        return dict(reports)

    def _match_simulated(self, name: str, rel: str, is_current: bool, by9: dict[str, str]) -> _Report | None:
        m = _SIM_FILENAME_RE.match(name)
        if not m:
            self._build_warnings.append(f"Skipped {rel}: filename has no BR. DEPT. NO. and BIN.")
            return None
        key = m["bdept"].replace("-", "") + m["bin"]
        bridge = by9.get(key)
        if bridge is None:
            # The filename names a BIN, so BR. DEPT. NO. alone must not be used.
            self._build_warnings.append(f"Skipped {rel}: {m['bdept']} BIN {m['bin']} is not one of the 200 bridges.")
            return None
        rtype = m["rtype"] if m["rtype"] in ("routine", "special") else None
        # Text is extracted lazily, only when this bridge is queried.
        return _Report(bridge, name, rel, "SIMULATED", rtype, is_current, m["date"])

    def _match_public(
        self, name: str, rel: str, by9: dict[str, str], by6: dict[str, list[str]]
    ) -> list[_Report]:
        pages = self.page_texts(rel)

        # 1. What each page says about bridge identity.
        page_bdepts: list[set[str]] = []
        bins_seen: dict[str, set[str]] = defaultdict(set)
        for p in pages:
            found: set[str] = set()
            for bd6, bin3 in _SN_TEXT_RE.findall(p.text):
                found.add(bd6)
                bins_seen[bd6].add(bin3)
            for letter, district, num in _BDEPT_TEXT_RE.findall(p.text):
                found.add(f"{letter}{district}{num}")
            page_bdepts.append(found)

        # 2. Assign pages to a BR. DEPT. NO.
        all_bdepts = set().union(*page_bdepts) if page_bdepts else set()
        assigned: list[str | None] = []
        if len(all_bdepts) == 1:
            only = next(iter(all_bdepts))
            assigned = [only] * len(pages)  # single-bridge document: every page
        else:
            current: str | None = None
            for found in page_bdepts:
                if len(found) == 1:
                    current = next(iter(found))
                    assigned.append(current)
                elif len(found) > 1:
                    current = None  # a page naming two bridges belongs to neither
                    assigned.append(None)
                else:
                    assigned.append(current)  # continuation page

        # 3. Resolve each BR. DEPT. NO. to one of the 200 bridges.
        resolved: dict[str, str] = {}
        for bd6 in all_bdepts:
            bins = bins_seen.get(bd6, set())
            if len(bins) == 1:
                bridge = by9.get(bd6 + next(iter(bins)))
            elif not bins and len(by6.get(bd6, [])) == 1:
                bridge = by6[bd6][0]
            else:
                bridge = None  # unknown BIN, conflicting BINs, or ambiguous BR. DEPT. NO.
            if bridge is not None:
                resolved[bd6] = bridge

        if not resolved:
            self._build_warnings.append(f"Skipped {rel}: no page matches one of the 200 bridges.")
            return []

        rtype = "routine" if "routine" in name.lower() else ("special" if "special" in name.lower() else None)
        out = []
        for bd6, bridge in sorted(resolved.items()):
            own = [p for p, a in zip(pages, assigned) if a == bd6 and len(p.text) >= MIN_PAGE_CHARS]
            if not own:
                continue
            date = _parse_text_date(" ".join(p.text for p in own))
            out.append(_Report(bridge, name, rel, "PUBLIC", rtype, True, date, own))
        return out

    # ---- search ---------------------------------------------------------

    def reports_for(self, bridge_id: str) -> list[_Report]:
        reports = self._reports_by_bridge().get(bridge_id, [])
        for r in reports:
            if not r.pages:
                r.pages = [p for p in self.page_texts(r.source_path) if len(p.text) >= MIN_PAGE_CHARS]
        return reports

    def retrieve(self, bridge_id: str, query: str | None = None, max_results: int = 5) -> dict:
        warnings: list[str] = []
        bid = bridge_id.strip().upper() if isinstance(bridge_id, str) else ""
        result = {"bridge_id": bid or ("" if bridge_id is None else str(bridge_id)), "evidence": [], "warnings": warnings}

        if not bid or bid not in set(self.bridge_ids()):
            warnings.append(
                f"Unknown bridge_id {bridge_id!r}: it is not one of the {len(self.bridge_ids())} "
                "STRUCTURE_NUMBER_008 values in DERIVED_bridges.csv."
            )
            return result

        if not isinstance(max_results, int) or isinstance(max_results, bool) or max_results < 1:
            warnings.append(f"max_results={max_results!r} is invalid; using 5.")
            max_results = 5
        elif max_results > MAX_RESULTS_CAP:
            warnings.append(f"max_results capped at {MAX_RESULTS_CAP}.")
            max_results = MAX_RESULTS_CAP

        reports = self.reports_for(bid)
        if not reports:
            warnings.append(f"No inspection reports are available for bridge {bid}.")
            return result

        query_terms = [t for t in _tokens(query) if t not in STOPWORDS] if query else []
        if query and not query_terms:
            warnings.append("The query has no searchable words; returning the latest condition summary instead.")

        hits: list[tuple[float, _Report, _Page, list[str]]] = []
        matched_query = False  # True only when pages matched the caller's query (not a fallback summary)
        if query_terms:
            hits = self._score(reports, query_terms)
            matched_query = bool(hits)
            if not hits:
                warnings.append(
                    f"No report page for {bid} mentions {query!r}; returning the latest condition summary instead."
                )
        if not hits:
            latest = max(reports, key=lambda r: (r.inspection_date or "", r.filename))
            hits = self._score([latest], [_stem(t) for t in DEFAULT_TERMS], default=True)
            if not hits:  # a report with text but none of the summary words
                hits = [(0.0, latest, p, []) for p in latest.pages]

        # Stable sorts, least significant key first: score desc, then newest
        # inspection (undated last), then page number, then filename.
        hits.sort(key=lambda h: (h[2].page, h[1].filename))
        hits.sort(key=lambda h: h[1].inspection_date or "", reverse=True)
        hits.sort(key=lambda h: h[0], reverse=True)
        for score, report, page, terms in hits[:max_results]:
            result["evidence"].append(
                {
                    "filename": report.filename,
                    "source_path": report.source_path,
                    "page": page.page,
                    "snippet": _snippet(page.text, terms, default=not query_terms),
                    "score": round(score, 3),
                    "source_type": report.source_type,
                    "report_type": report.report_type,
                    "is_current": report.is_current,
                    "inspection_date": report.inspection_date,
                    "matched_query": matched_query,
                }
            )

        if any(e["source_type"] == "SIMULATED" for e in result["evidence"]):
            warnings.append(
                "Some evidence comes from SIMULATED reports: bridge identity and NBI ratings are real, "
                "findings and narrative are synthetic."
            )
        return result

    @staticmethod
    def _score(reports: list[_Report], terms: list[str], default: bool = False):
        pages = [(r, p, Counter(_tokens(p.text))) for r in reports for p in r.pages]
        n = len(pages)
        unique_terms = list(dict.fromkeys(terms))
        df = {t: sum(1 for _, _, c in pages if c[t]) for t in unique_terms}
        hits = []
        for report, page, counts in pages:
            matched = [t for t in unique_terms if counts[t]]
            if not matched:
                continue
            score = 0.0
            for t in matched:
                idf = 1.0 if default else math.log(1 + n / df[t])
                score += (1 + math.log(counts[t])) * idf
            if default:
                # Prefer pages with a findings heading over the form's ratings legend.
                score += 10.0 * sum(1 for a in DEFAULT_ANCHORS if a in page.text)
            else:
                score *= len(matched) / len(unique_terms)  # favour pages that match every word
            hits.append((score, report, page, matched))
        return hits


def _snippet(text: str, terms: list[str], default: bool = False) -> str:
    """About SNIPPET_CHARS characters of the page around the best match."""
    if len(text) <= SNIPPET_CHARS:
        return text
    start = 0
    if default:
        upper = text.upper()
        anchors = [upper.find(a) for a in DEFAULT_ANCHORS if upper.find(a) >= 0]
        if anchors:
            start = min(anchors)
    elif terms:
        lower = text.lower()
        # Terms are stemmed ("deficiency" from "deficiencies"), so search their stem prefix.
        needles = {t[:-1] if t.endswith("y") and len(t) > 3 else t for t in terms}
        positions = sorted(m.start() for t in needles for m in re.finditer(re.escape(t), lower))
        if positions:
            # Window that covers the most matches.
            best, best_count = positions[0], 0
            for p in positions:
                count = sum(1 for q in positions if p <= q < p + SNIPPET_CHARS)
                if count > best_count:
                    best, best_count = p, count
            start = max(0, best - 60)
            space = text.rfind(" ", 0, start)
            start = space + 1 if space >= 0 and start > 0 else start
    end = min(len(text), start + SNIPPET_CHARS)
    if end < len(text):
        space = text.rfind(" ", start, end)
        end = space if space > start else end
    return ("…" if start > 0 else "") + text[start:end].strip() + ("…" if end < len(text) else "")


def configured_data_dir() -> Path:
    """The ``bridge_data_dir`` setting (env ``BRIDGE_DATA_DIR``), the folder the dashboard reads too.

    Falls back to ``DEFAULT_DATA_DIR`` (the setting's own default) if the settings cannot be loaded.
    """
    try:
        from app.core.config import get_settings

        return Path(get_settings().bridge_data_dir)
    except Exception:
        return DEFAULT_DATA_DIR


_default_index: EvidenceIndex | None = None
_default_lock = threading.Lock()


def get_index() -> EvidenceIndex:
    global _default_index
    with _default_lock:
        if _default_index is None:
            _default_index = EvidenceIndex(data_dir=configured_data_dir())
        return _default_index


def retrieve_evidence(bridge_id: str, query: str | None = None, max_results: int = 5) -> dict:
    """Return inspection-report evidence for one bridge.

    Never raises for an unknown bridge or a bridge without reports: the
    result then has an empty ``evidence`` list and a message in ``warnings``.
    """
    return get_index().retrieve(bridge_id, query, max_results)
