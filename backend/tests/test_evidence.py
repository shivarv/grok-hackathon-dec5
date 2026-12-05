"""Tests for app.agent.evidence against the real hackathon dataset.

The dataset must be present in backend/data/bridges/. Tests 1-5 use a
temporary cache folder so they never depend on (or write to) the shared
backend/data/cache/. Test 6 builds its own tiny data folder.
"""

import json
import os
import re
import shutil
from pathlib import Path

import pymupdf
import pytest

from app.agent.evidence import DEFAULT_DATA_DIR, SNIPPET_CHARS, EvidenceIndex, retrieve_evidence

pytestmark = pytest.mark.skipif(
    not (DEFAULT_DATA_DIR / "DERIVED_bridges.csv").exists(), reason="bridges dataset not in backend/data/bridges"
)

EVIDENCE_KEYS = {
    "filename", "source_path", "page", "snippet", "score",
    "source_type", "report_type", "is_current", "inspection_date", "matched_query",
}

# PUBLIC reports and the bridge each one belongs to (from the dataset inspection).
PUBLIC_MAP = {
    "ashfield_A-13-015_beldingville_rd_2025.pdf": "A130150FKMUNNBI",
    "ashfield_A-13-023_bullitt_rd_2025.pdf": "A130230FLMUNNBI",
    "ashfield_A-13-024_williamsburg_rd_2025.pdf": "A130240EFMUNNBI",
    "ashfield_A-13-025_burton_hill_rd_2025.pdf": "A130250FJMUNNBI",
    "ashfield_A-13-028_watson_rd_2025.pdf": "A13028C6VMUNNBI",
    "ashfield_apple_valley_upper_clesson_brook_2025.pdf": "A130200FMMUNNBI",
    "pittsfield_P-10-023_routine_epa693676.pdf": "P1002301RMUNNBI",
}


@pytest.fixture(scope="module")
def index(tmp_path_factory):
    return EvidenceIndex(DEFAULT_DATA_DIR, tmp_path_factory.mktemp("cache"))


def _check_shape(result, bridge_id):
    json.dumps(result)  # must be JSON-serializable
    assert result["bridge_id"] == bridge_id
    assert isinstance(result["warnings"], list)
    for e in result["evidence"]:
        assert set(e) == EVIDENCE_KEYS
        assert e["source_type"] in ("PUBLIC", "SIMULATED")
        assert e["report_type"] in ("routine", "special", None)
        assert isinstance(e["page"], int) and e["page"] >= 1
        assert len(e["snippet"]) <= SNIPPET_CHARS + 2  # plus leading/trailing ellipsis
        assert not os.path.isabs(e["source_path"])
        assert (DEFAULT_DATA_DIR / e["source_path"]).exists()


def _belongs_to(filename, bridge_id):
    """True when the report file is one of bridge_id's own reports."""
    m = re.match(r"^([A-Z]-\d{2}-\d{3})_([0-9A-Z]{3})_", filename)
    if m:  # SIMULATED: BR. DEPT. NO. + BIN in the filename
        return m[1].replace("-", "") + m[2] == bridge_id[:9]
    return PUBLIC_MAP.get(filename) == bridge_id


# 1. A bridge with a PUBLIC report
def test_public_report_bridge(index):
    bid = "A130250FJMUNNBI"  # Ashfield, Burton Hill Rd (A-13-025, BIN 0FJ)
    result = index.retrieve(bid, "bearing", max_results=5)
    _check_shape(result, bid)
    assert result["evidence"], result["warnings"]
    for e in result["evidence"]:
        assert e["filename"] == "ashfield_A-13-025_burton_hill_rd_2025.pdf"
        assert e["source_type"] == "PUBLIC"
        assert e["inspection_date"] == "2025-03-31"
        assert "bearing" in e["snippet"].lower()
    scores = [e["score"] for e in result["evidence"]]
    assert scores == sorted(scores, reverse=True)


def test_public_report_without_bin_in_filename(index):
    # apple_valley has no ID in its filename; "A-13-020" / BIN 0FM is in its text.
    result = index.retrieve("A130200FMMUNNBI")
    assert {e["filename"] for e in result["evidence"]} == {"ashfield_apple_valley_upper_clesson_brook_2025.pdf"}


def test_pittsfield_returns_only_its_own_pages(index):
    # The EPA PDF holds P-10-023 (pages 4-15) and P-10-055 (pages 16-23, not one of the 200).
    result = index.retrieve("P1002301RMUNNBI", "inspection", max_results=20)
    pages = {e["page"] for e in result["evidence"]}
    assert pages and pages <= set(range(4, 16))
    assert all(e["inspection_date"] == "2023-10-24" for e in result["evidence"])
    assert all("P-10-055" not in e["snippet"] for e in result["evidence"])


# 2. A bridge with SIMULATED reports, current and prior
def test_simulated_current_and_prior(index):
    bid = "B160524FEDOTNBI"  # B-16-052, BIN 4FE
    result = index.retrieve(bid, "superstructure condition", max_results=20)
    _check_shape(result, bid)
    by_file = {e["filename"]: e for e in result["evidence"]}
    assert set(by_file) == {
        "B-16-052_4FE_Boston_routine_2024-08-03.pdf",
        "B-16-052_4FE_Boston_routine_2022-07-27.pdf",
    }
    assert by_file["B-16-052_4FE_Boston_routine_2024-08-03.pdf"]["is_current"] is True
    assert by_file["B-16-052_4FE_Boston_routine_2022-07-27.pdf"]["is_current"] is False
    assert all(e["source_type"] == "SIMULATED" and e["report_type"] == "routine" for e in result["evidence"])
    assert any("SIMULATED" in w for w in result["warnings"])


def test_no_query_returns_latest_report_summary(index):
    result = index.retrieve("B160524FEDOTNBI", None, max_results=3)
    assert len(result["evidence"]) == 3
    assert {e["inspection_date"] for e in result["evidence"]} == {"2024-08-03"}
    assert result["evidence"][0]["page"] == 1
    assert "CONDITION RATINGS" in result["evidence"][0]["snippet"]


def test_ties_are_deterministic(index):
    first = index.retrieve("B160524FEDOTNBI", "deck", max_results=10)
    second = index.retrieve("B160524FEDOTNBI", "deck", max_results=10)
    assert first == second
    keys = [(-e["score"], e["inspection_date"], e["page"]) for e in first["evidence"]]
    for a, b in zip(keys, keys[1:]):
        if a[0] == b[0]:  # same score: newer inspection first, then lower page
            assert a[1] > b[1] or (a[1] == b[1] and a[2] < b[2])


def test_matched_query_flag(index):
    bid = "B160524FEDOTNBI"
    matched = index.retrieve(bid, "joint seal", max_results=3)
    assert matched["evidence"] and all(e["matched_query"] is True for e in matched["evidence"])

    fallback = index.retrieve(bid, "zzzqqq-nothing", max_results=3)
    assert fallback["evidence"] and all(e["matched_query"] is False for e in fallback["evidence"])
    assert any("returning the latest condition summary" in w for w in fallback["warnings"])

    no_query = index.retrieve(bid, None, max_results=3)
    assert all(e["matched_query"] is False for e in no_query["evidence"])


# 3. A bridge with no inspection reports
def test_bridge_without_reports(index):
    bid = "B160174WYDOTNBI"  # valid bridge, no report for BIN 4WY
    result = index.retrieve(bid, "deck")
    _check_shape(result, bid)
    assert result["evidence"] == []
    assert any("No inspection reports" in w for w in result["warnings"])


# 4. Bridges sharing a BR. DEPT. NO. but with different BINs
def test_shared_bdept_no_cross_contamination(index):
    siblings = ["B160174WYDOTNBI", "B160174WVDOTNBI", "B160174WUDOTNBI", "B160174WXDOTNBI", "B160174X2DOTNBI"]
    for bid in siblings:
        files = {e["filename"] for e in index.retrieve(bid, None, max_results=20)["evidence"]}
        if bid == "B160174X2DOTNBI":
            assert files == {"B-16-017_4X2_Boston_routine_2023-11-21.pdf"}
        else:
            assert files == set(), f"{bid} got {files}"


def test_every_bridge_gets_only_its_own_reports(index):
    for bid in index.bridge_ids():
        for e in index.retrieve(bid, None, max_results=20)["evidence"]:
            assert _belongs_to(e["filename"], bid), f"{e['filename']} returned for {bid}"
            assert "plymouth" not in e["filename"]
            assert "SCANNED" not in e["filename"]


# 5. An invalid bridge ID
@pytest.mark.parametrize("bad", ["NOT_A_BRIDGE", "", "P130119KMMUNNBI", "B16017", None, 12345])
def test_invalid_bridge_id(index, bad):
    result = index.retrieve(bad, "deck")
    json.dumps(result)
    assert result["evidence"] == []
    assert any("Unknown bridge_id" in w for w in result["warnings"])


def test_public_entry_point_never_raises():
    assert retrieve_evidence("NOT_A_BRIDGE")["evidence"] == []
    assert retrieve_evidence("B160524FEDOTNBI", "zzzqqq-nothing", max_results=0)["evidence"]  # falls back


# 6. Page numbers are 1-based; a changed PDF is re-extracted, not served from stale cache
def _write_pdf(path: Path, page_texts: list[str]) -> None:
    doc = pymupdf.open()
    for text in page_texts:
        doc.new_page().insert_text((72, 72), text, fontsize=11)
    doc.save(path)
    doc.close()


def test_one_based_pages_and_cache_invalidation(tmp_path):
    data = tmp_path / "bridges"
    folder = data / "docs" / "SIMULATED_inspection_reports"
    folder.mkdir(parents=True)
    shutil.copy(DEFAULT_DATA_DIR / "DERIVED_bridges.csv", data / "DERIVED_bridges.csv")
    pdf = folder / "B-16-052_4FE_Boston_routine_2024-08-03.pdf"
    _write_pdf(pdf, ["Cover page with nothing special", "Pier cap shows marker alpha", "Closing page text here"])

    index = EvidenceIndex(data, tmp_path / "cache")
    hit = index.retrieve("B160524FEDOTNBI", "alpha")["evidence"]
    assert [e["page"] for e in hit] == [2]  # second page in a viewer, index 1 in PyMuPDF
    assert index.extractions == 1
    cache_files = list((tmp_path / "cache" / "evidence").glob("*.json"))
    assert len(cache_files) == 1

    # Unchanged PDF: a fresh index reads the cache instead of the PDF.
    again = EvidenceIndex(data, tmp_path / "cache")
    assert again.retrieve("B160524FEDOTNBI", "alpha")["evidence"][0]["page"] == 2
    assert again.extractions == 0

    # Change the PDF (new content, so size and mtime change) and query again.
    _write_pdf(pdf, ["Cover", "Nothing here now", "Deck marker bravo appears on the third page now"])
    stat = pdf.stat()
    os.utime(pdf, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))
    fresh = EvidenceIndex(data, tmp_path / "cache")
    result = fresh.retrieve("B160524FEDOTNBI", "bravo")["evidence"]
    assert fresh.extractions == 1
    assert [e["page"] for e in result] == [3]
    stale = fresh.retrieve("B160524FEDOTNBI", "alpha")
    assert any("mentions 'alpha'" in w for w in stale["warnings"])  # old text is gone
    assert all("alpha" not in e["snippet"] for e in fresh.retrieve("B160524FEDOTNBI", None, 10)["evidence"])
