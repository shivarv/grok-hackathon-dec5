# Track 2: Bridges (MassDOT and towns)

> **Disclaimer:** Hackathon exercise using public and simulated data. Not an official MassDOT inspection or work order.

## Labels
- `PUBLIC_*`: real published data (NBI, MassDOT bid prices and project lists, NOAA storms, real town-posted inspection reports). See `SOURCES.csv`.
- `DERIVED_*`: built from public sources by the organizers: joined, columns added, tables parsed out of PDFs, or summarized. Every value traces back to a published source, but the processing could introduce errors; check the original when it matters.
- `SIMULATED_*`: synthetic stand-ins for records MassDOT and towns hold internally (most inspection reports, maintenance work orders, crew calendars). Every simulated report page is watermarked "SYNTHETIC - NOT A REAL INSPECTION".

## The 200 bridges
Real bridges from the 2025 National Bridge Inventory: **140 in Greater Boston** (Boston, Cambridge, Somerville) and **60 in Western Massachusetts** (MassDOT District 1, including Ashfield and Pittsfield, where real inspection reports are public). Condition mix: 50 Good, 111 Fair, 39 Poor.

## Join keys
- `STRUCTURE_NUMBER_008` (NBI Item 8, e.g. `A130250FJMUNNBI`) joins every bridge file.
- In reports the same bridge appears as BR. DEPT. NO. `A-13-025` + BIN `0FJ` (characters 1-6 and 7-9 of the structure number).
- Everything is also in `bridges.sqlite`.

## Files
| File | Label | What it is |
|---|---|---|
| `DERIVED_bridges.csv` | DERIVED | 200 bridges, all 123 NBI fields + town + cluster. |
| `DERIVED_rating_history.csv` | DERIVED | Every NBI field for each bridge, every year 1992-2025 where it can be linked (well covered from 1997; older numbering links only 8 bridges). **Join on `CURRENT_STRUCTURE_NUMBER_008`**: `STRUCTURE_NUMBER_008` keeps the number used that year (e.g. MHD instead of DOT before 2010). `LINK_METHOD` says how each row was linked. |
| `DERIVED_elements.csv` | DERIVED | Element-level condition quantities with element names added (104 NHS bridges). Statewide version in `stretch/`. |
| `DERIVED_unit_costs.csv` | DERIVED | Parsed from PDF: 553 real pay items with engineer's estimate, low bid and average bid from three 2026 MassDOT bridge contracts. |
| `DERIVED_projects.csv` | DERIVED | MassDOT design-build project list (61 projects), parsed from PDF. |
| `PUBLIC_storm_events.csv` | PUBLIC | NOAA storm events in Massachusetts, 2015-2026 (floods drive scour checks). |
| `SIMULATED_work_orders.csv` | SIMULATED | ~3,000 maintenance work orders, Dec 2021-Nov 2026. |
| `SIMULATED_crews_calendar.csv` | SIMULATED | Crew capacity, skills and winter restrictions. |
| `docs/PUBLIC_inspection_reports/` | PUBLIC | 9 real inspection reports (Ashfield 2025, Plymouth, Pittsfield). |
| `docs/SIMULATED_inspection_reports/` | SIMULATED | 61 reports for other bridges (routine, special, post-flood). |
| `docs/SIMULATED_inspection_reports_prior/` | SIMULATED | Previous-cycle reports for 29 of them. |
| `docs/SIMULATED_scanned/` | SIMULATED | 10 reports as noisy scanned images (OCR test). |
| `docs/PUBLIC_bid_tabulations/`, `docs/PUBLIC_town_assessments/` | PUBLIC | Real bid tabs; a real town bridge ranking study (Lunenburg). |
| `rules/` | PUBLIC + DERIVED | MassDOT inspection handbook ch. 4 and 9, FHWA coding guide, Small Bridge Program. |
| `templates/` | PUBLIC | MassDOT standard bridge project schedules (state and municipal right-of-way). |
| `stretch/` | PUBLIC | All 5,311 Massachusetts NBI records and all 2025 element data (2,310 bridges) for a scale test. |
