# Data dictionary: bridges

Auto-generated from the files. PUBLIC = real published data, as published; DERIVED = built from public sources (joined, parsed, columns added, summarized); SIMULATED = synthetic stand-in for owner-internal data.

## DERIVED_bridges.csv
Rows: 200

| Column | Example | Notes |
|---|---|---|
| STATE_CODE_001 | 25 |  |
| STRUCTURE_NUMBER_008 | B160174WYDOTNBI | NBI Item 8, structure number. MassDOT pattern: BR. DEPT. NO. (6 chars) + BIN (3 chars) + owner/record suffix. Join key across bridge files. |
| RECORD_TYPE_005A | 1 |  |
| ROUTE_PREFIX_005B | 2 |  |
| SERVICE_LEVEL_005C | 1 |  |
| ROUTE_NUMBER_005D | 00001 |  |
| DIRECTION_005E | 1 |  |
| HIGHWAY_DISTRICT_002 | 06 | NBI Item 2, MassDOT highway district (01 = Western MA, 06 = Greater Boston). |
| COUNTY_CODE_003 | 025 |  |
| PLACE_CODE_004 | 07000 | NBI Item 4, Census place code. TOWN is decoded from it. |
| TOWN | Boston | Town name decoded from PLACE_CODE_004 using Census 2020 county subdivisions. |
| FEATURES_DESC_006A | HWY   CHELSEA LOCAL STRE | NBI Item 6A, feature crossed (WATER, road, railroad). |
| CRITICAL_FACILITY_006B |  |  |
| FACILITY_CARRIED_007 | US  1 NB/LOW DECK | NBI Item 7, road carried by the bridge. |
| LOCATION_009 | CHEL APPR LOW |  |
| MIN_VERT_CLR_010 | 4.88 |  |
| KILOPOINT_011 | 67.269 |  |
| BASE_HWY_NETWORK_012 | 1 |  |
| LRS_INV_ROUTE_013A | 0000000000 |  |
| SUBROUTE_NO_013B | 0 |  |
| LAT_016 | 42232420 |  |
| LONG_017 | 071023027 |  |
| DETOUR_KILOS_019 | 8 | NBI Item 19, detour length in km if the bridge closes. |
| TOLL_020 | 1 |  |
| MAINTENANCE_021 | 01 |  |
| OWNER_022 | 01 |  |
| FUNCTIONAL_CLASS_026 | 12 |  |
| YEAR_BUILT_027 | 1950 | NBI Item 27. |
| TRAFFIC_LANES_ON_028A | 3 |  |
| TRAFFIC_LANES_UND_028B | 2 |  |
| ADT_029 | 42492 | NBI Item 29, average daily traffic. |
| YEAR_ADT_030 | 2022 |  |
| DESIGN_LOAD_031 | 5 |  |
| APPR_WIDTH_MT_032 | 11 |  |
| MEDIAN_CODE_033 | 0 |  |
| DEGREES_SKEW_034 | 0 |  |
| STRUCTURE_FLARED_035 | 0 |  |
| RAILINGS_036A | 0 |  |
| TRANSITIONS_036B | 0 |  |
| APPR_RAIL_036C | 0 |  |
| APPR_RAIL_END_036D | 0 |  |
| HISTORY_037 | 3 |  |
| NAVIGATION_038 | N |  |
| NAV_VERT_CLR_MT_039 | 0 |  |
| NAV_HORR_CLR_MT_040 | 0 |  |
| OPEN_CLOSED_POSTED_041 | A | NBI Item 41: A open, B open pending action, D open with temporary shoring, E temporary structure, K closed, P posted for load, R posted for other reasons. |
| SERVICE_ON_042A | 1 |  |
| SERVICE_UND_042B | 1 |  |
| STRUCTURE_KIND_043A | 3 |  |
| STRUCTURE_TYPE_043B | 03 |  |
| APPR_KIND_044A | 0 |  |
| APPR_TYPE_044B | 00 |  |
| MAIN_UNIT_SPANS_045 | 30 |  |
| APPR_SPANS_046 | 0 |  |
| HORR_CLR_MT_047 | 11 |  |
| MAX_SPAN_LEN_MT_048 | 31.4 |  |
| STRUCTURE_LEN_MT_049 | 862.3 |  |
| LEFT_CURB_MT_050A | 0.7 |  |
| RIGHT_CURB_MT_050B | 0.7 |  |
| ROADWAY_WIDTH_MT_051 | 11 |  |
| DECK_WIDTH_MT_052 | 12.7 |  |
| VERT_CLR_OVER_MT_053 | 4.7 |  |
| VERT_CLR_UND_REF_054A | H |  |
| VERT_CLR_UND_054B | 4.24 |  |
| LAT_UND_REF_055A | H |  |
| LAT_UND_MT_055B | 3.7 |  |
| LEFT_LAT_UND_MT_056 | 3.7 |  |
| DECK_COND_058 | 7 | NBI Item 58 deck rating, 0-9 (9 excellent, 4 poor, 2 critical, N = not applicable). |
| SUPERSTRUCTURE_COND_059 | 4 | NBI Item 59 superstructure rating, 0-9. |
| SUBSTRUCTURE_COND_060 | 5 | NBI Item 60 substructure rating, 0-9. |
| CHANNEL_COND_061 | N | NBI Item 61 channel/channel protection rating, 0-9. |
| CULVERT_COND_062 | N | NBI Item 62 culvert rating, 0-9. |
| OPR_RATING_METH_063 | 1 |  |
| OPERATING_RATING_064 | 18 |  |
| INV_RATING_METH_065 | 1 |  |
| INVENTORY_RATING_066 | 10.8 |  |
| STRUCTURAL_EVAL_067 | 2 |  |
| DECK_GEOMETRY_EVAL_068 | 2 |  |
| UNDCLRENCE_EVAL_069 | 2 |  |
| POSTING_EVAL_070 | 0 |  |
| WATERWAY_EVAL_071 | N |  |
| APPR_ROAD_EVAL_072 | 7 |  |
| WORK_PROPOSED_075A | 31 |  |
| WORK_DONE_BY_075B | 1 |  |
| IMP_LEN_MT_076 | 863 |  |
| DATE_OF_INSPECT_090 | 1123 | NBI Item 90, last inspection date (MMYY). |
| INSPECT_FREQ_MONTHS_091 | 12 | NBI Item 91, inspection frequency in months. |
| FRACTURE_092A | Y24 |  |
| UNDWATER_LOOK_SEE_092B | N |  |
| SPEC_INSPECT_092C | Y12 |  |
| FRACTURE_LAST_DATE_093A | 1123 |  |
| UNDWATER_LAST_DATE_093B | 0125 |  |
| SPEC_LAST_DATE_093C | 1123 |  |
| BRIDGE_IMP_COST_094 | 150150 |  |
| ROADWAY_IMP_COST_095 | 15016 |  |
| TOTAL_IMP_COST_096 | 225226 |  |
| YEAR_OF_IMP_097 | 2025 |  |
| OTHER_STATE_CODE_098A |  |  |
| OTHER_STATE_PCNT_098B |  |  |
| OTHR_STATE_STRUC_NO_099 |  |  |
| STRAHNET_HIGHWAY_100 | 0 |  |
| PARALLEL_STRUCTURE_101 | R |  |
| TRAFFIC_DIRECTION_102 | 1 |  |
| TEMP_STRUCTURE_103 | T |  |
| HIGHWAY_SYSTEM_104 | 1 |  |
| FEDERAL_LANDS_105 | 0 |  |
| YEAR_RECONSTRUCTED_106 | 0 | NBI Item 106 (0 = never). |
| DECK_STRUCTURE_TYPE_107 | 4 |  |
| SURFACE_TYPE_108A | 6 |  |
| MEMBRANE_TYPE_108B | 0 |  |
| DECK_PROTECTION_108C | 0 |  |
| PERCENT_ADT_TRUCK_109 | 7 | NBI Item 109, percent trucks. |
| NATIONAL_NETWORK_110 | 0 |  |
| PIER_PROTECTION_111 | 1 |  |
| BRIDGE_LEN_IND_112 | Y |  |
| SCOUR_CRITICAL_113 | N | NBI Item 113: 3 or lower = scour critical; 4-5 stable but monitor; 8 stable; N not over water. |
| FUTURE_ADT_114 | 70595 |  |
| YEAR_OF_FUTURE_ADT_115 | 2032 |  |
| MIN_NAV_CLR_MT_116 | 0 |  |
| FED_AGENCY | N |  |
| SUBMITTED_BY | 25 |  |
| BRIDGE_CONDITION | P | FHWA overall condition: G good, F fair, P poor (lowest of items 58-62). |
| LOWEST_RATING | 4 |  |
| DECK_AREA | 10951.21 |  |
| CLUSTER | Greater Boston | Hackathon selection cluster: Greater Boston (140) or Western MA (60). |

## DERIVED_elements.csv
Rows: 1,278

| Column | Example | Notes |
|---|---|---|
| STRUCTURE_NUMBER_008 | B160114F2DOTNBI | NBI Item 8, structure number. MassDOT pattern: BR. DEPT. NO. (6 chars) + BIN (3 chars) + owner/record suffix. Join key across bridge files. |
| ELEMENT_NO | 144 | AASHTO/FHWA element number; numbers 1000+ are defect codes under PARENT_ELEMENT_NO. |
| ELEMENT_NAME | Reinforced concrete arch |  |
| PARENT_ELEMENT_NO | 330 |  |
| TOTAL_QTY | 207 |  |
| CS1_GOOD | 74 | Quantity in condition state 1 (good). CS2 fair, CS3 poor, CS4 severe. |
| CS2_FAIR | 118 |  |
| CS3_POOR | 15 |  |
| CS4_SEVERE | 0 |  |

## DERIVED_projects.csv
Rows: 61

| Column | Example | Notes |
|---|---|---|
| source | MassDOT Highway Division Design Build Pr |  |
| project_id | 107700 |  |
| description | BURLINGTON- BILLERICA- BURLINGTON- CHELM |  |
| project_type | Highway Construction |  |
| project_status | Completed |  |
| rfloi_advt_date | - |  |
| ad_date_rfp_issued | Dec-99 |  |
| district | District 4 |  |
| location | BEDFORD - BILLERICA - BURLINGTON - CHELM |  |
| design_builder | SPS/Bayside Engineering |  |
| contract_bid_or_estimate_usd | 385140132.0 |  |
| is_bridge | False |  |

## DERIVED_rating_history.csv
Rows: 4,814

| Column | Example | Notes |
|---|---|---|
| NBI_YEAR | 1992 | Year of the NBI submission the row comes from. |
| CURRENT_STRUCTURE_NUMBER_008 | W41025001DOTNBI |  |
| LINK_METHOD | BIN (first 3 characters, pre-2001 number |  |
| STATE_CODE_001 | 25 |  |
| STRUCTURE_NUMBER_008 | 001111002101 | NBI Item 8, structure number. MassDOT pattern: BR. DEPT. NO. (6 chars) + BIN (3 chars) + owner/record suffix. Join key across bridge files. |
| RECORD_TYPE_005A | 1 |  |
| ROUTE_PREFIX_005B | 2 |  |
| SERVICE_LEVEL_005C | 1 |  |
| ROUTE_NUMBER_005D | 00007 |  |
| DIRECTION_005E | 0 |  |
| HIGHWAY_DISTRICT_002 | 01 | NBI Item 2, MassDOT highway district (01 = Western MA, 06 = Greater Boston). |
| COUNTY_CODE_003 | 003 |  |
| PLACE_CODE_004 | 26815 | NBI Item 4, Census place code. TOWN is decoded from it. |
| FEATURES_DESC_006A | WATER GREEN RIVER | NBI Item 6A, feature crossed (WATER, road, railroad). |
| CRITICAL_FACILITY_006B | * |  |
| FACILITY_CARRIED_007 | US  7 | NBI Item 7, road carried by the bridge. |
| LOCATION_009 | 0.2 MI N OF SHEFFIELD TL |  |
| MIN_VERT_CLR_010 | 99.99 |  |
| KILOPOINT_011 | 0 |  |
| BASE_HWY_NETWORK_012 | 0 |  |
| LRS_INV_ROUTE_013A | 0000000000 |  |
| SUBROUTE_NO_013B | 0 |  |
| LAT_016 | 42102400 |  |
| LONG_017 | 070224200 |  |
| DETOUR_KILOS_019 | 10 | NBI Item 19, detour length in km if the bridge closes. |
| TOLL_020 | 3 |  |
| MAINTENANCE_021 | 01 |  |
| OWNER_022 | 01 |  |
| FUNCTIONAL_CLASS_026 | 02 |  |
| YEAR_BUILT_027 | 1947 | NBI Item 27. |
| TRAFFIC_LANES_ON_028A | 2 |  |
| TRAFFIC_LANES_UND_028B | 0 |  |
| ADT_029 | 7760 | NBI Item 29, average daily traffic. |
| YEAR_ADT_030 | 1988 |  |
| DESIGN_LOAD_031 | 4 |  |
| APPR_WIDTH_MT_032 | 12.2 |  |
| MEDIAN_CODE_033 | 0 |  |
| DEGREES_SKEW_034 | 15 |  |
| STRUCTURE_FLARED_035 | 0 |  |
| RAILINGS_036A | 0 |  |
| TRANSITIONS_036B | 1 |  |
| APPR_RAIL_036C | 1 |  |
| APPR_RAIL_END_036D | 1 |  |
| HISTORY_037 | 4 |  |
| NAVIGATION_038 | 0 |  |
| NAV_VERT_CLR_MT_039 | 0 |  |
| NAV_HORR_CLR_MT_040 | 0 |  |
| OPEN_CLOSED_POSTED_041 | A | NBI Item 41: A open, B open pending action, D open with temporary shoring, E temporary structure, K closed, P posted for load, R posted for other reasons. |
| SERVICE_ON_042A | 1 |  |
| SERVICE_UND_042B | 5 |  |
| STRUCTURE_KIND_043A | 4 |  |
| STRUCTURE_TYPE_043B | 02 |  |
| APPR_KIND_044A | 0 |  |
| APPR_TYPE_044B | 00 |  |
| MAIN_UNIT_SPANS_045 | 3 |  |
| APPR_SPANS_046 | 0 |  |
| HORR_CLR_MT_047 | 12.8 |  |
| MAX_SPAN_LEN_MT_048 | 23.8 |  |
| STRUCTURE_LEN_MT_049 | 40.5 |  |
| LEFT_CURB_MT_050A | 0 |  |
| RIGHT_CURB_MT_050B | 0 |  |
| ROADWAY_WIDTH_MT_051 | 12.2 |  |
| DECK_WIDTH_MT_052 | 14.3 |  |
| VERT_CLR_OVER_MT_053 | 99.99 |  |
| VERT_CLR_UND_REF_054A | N |  |
| VERT_CLR_UND_054B | 0 |  |
| LAT_UND_REF_055A | N |  |
| LAT_UND_MT_055B | 0 |  |
| LEFT_LAT_UND_MT_056 | 0 |  |
| DECK_COND_058 | 4 | NBI Item 58 deck rating, 0-9 (9 excellent, 4 poor, 2 critical, N = not applicable). |
| SUPERSTRUCTURE_COND_059 | 7 | NBI Item 59 superstructure rating, 0-9. |
| SUBSTRUCTURE_COND_060 | 7 | NBI Item 60 substructure rating, 0-9. |
| CHANNEL_COND_061 | 5 | NBI Item 61 channel/channel protection rating, 0-9. |
| CULVERT_COND_062 | N | NBI Item 62 culvert rating, 0-9. |
| OPR_RATING_METH_063 | 2 |  |
| OPERATING_RATING_064 | 99.9 |  |
| INV_RATING_METH_065 | 2 |  |
| INVENTORY_RATING_066 | 39.7 |  |
| STRUCTURAL_EVAL_067 | 7 |  |
| DECK_GEOMETRY_EVAL_068 | 5 |  |
| UNDCLRENCE_EVAL_069 | N |  |
| POSTING_EVAL_070 | 5 |  |
| WATERWAY_EVAL_071 | 7 |  |
| APPR_ROAD_EVAL_072 | 6 |  |
| WORK_PROPOSED_075A | 35 |  |
| WORK_DONE_BY_075B | 1 |  |
| IMP_LEN_MT_076 | 0 |  |
| DATE_OF_INSPECT_090 | 191 | NBI Item 90, last inspection date (MMYY). |
| INSPECT_FREQ_MONTHS_091 | 24 | NBI Item 91, inspection frequency in months. |
| FRACTURE_092A | N00 |  |
| UNDWATER_LOOK_SEE_092B | N00 |  |
| SPEC_INSPECT_092C | N00 |  |
| FRACTURE_LAST_DATE_093A | 0496 |  |
| UNDWATER_LAST_DATE_093B | 0684 |  |
| SPEC_LAST_DATE_093C | 0797 |  |
| BRIDGE_IMP_COST_094 | 0 |  |
| ROADWAY_IMP_COST_095 | 0 |  |
| TOTAL_IMP_COST_096 | 0 |  |
| YEAR_OF_IMP_097 | 2000 |  |
| OTHER_STATE_CODE_098A | 086 |  |
| OTHER_STATE_PCNT_098B |  |  |
| OTHR_STATE_STRUC_NO_099 |  |  |
| STRAHNET_HIGHWAY_100 | 1 |  |
| PARALLEL_STRUCTURE_101 | N |  |
| TRAFFIC_DIRECTION_102 | 2 |  |
| TEMP_STRUCTURE_103 | T |  |
| HIGHWAY_SYSTEM_104 | 1 |  |
| FEDERAL_LANDS_105 | 0 |  |
| YEAR_RECONSTRUCTED_106 | 0 | NBI Item 106 (0 = never). |
| DECK_STRUCTURE_TYPE_107 | 1 |  |
| SURFACE_TYPE_108A | 6 |  |
| MEMBRANE_TYPE_108B | 1 |  |
| DECK_PROTECTION_108C | 0 |  |
| PERCENT_ADT_TRUCK_109 | 10 | NBI Item 109, percent trucks. |
| NATIONAL_NETWORK_110 | 0 |  |
| PIER_PROTECTION_111 | 1 |  |
| BRIDGE_LEN_IND_112 | Y |  |
| SCOUR_CRITICAL_113 | 6 | NBI Item 113: 3 or lower = scour critical; 4-5 stable but monitor; 8 stable; N not over water. |
| FUTURE_ADT_114 | 28621 |  |
| YEAR_OF_FUTURE_ADT_115 | 2010 |  |
| MIN_NAV_CLR_MT_116 | 0 |  |
| FED_AGENCY | N |  |
| DATE_LAST_UPDATE | 5/10/1995 |  |
| TYPE_LAST_UPDATE | B |  |
| DEDUCT_CODE | A |  |
| REMARKS | 4 |  |
| PROGRAM_CODE | 1190 |  |
| PROJ_NO | 1037004 |  |
| PROJ_SUFFIX | 0 |  |
| NBI_TYPE_OF_IMP | 09 |  |
| DTL_TYPE_OF_IMP | 09 |  |
| SPECIAL_CODE |  |  |
| STEP_CODE | 5 |  |
| STATUS_WITH_10YR_RULE | 1 |  |
| SUFFICIENCY_ASTERC | * |  |
| SUFFICIENCY_RATING | 90.3 |  |
| STATUS_NO_10YR_RULE | Y |  |
| CAT10 |  |  |
| CAT23 |  |  |
| CAT29 |  |  |
| SUBMITTED_BY |  |  |
| BRIDGE_CONDITION |  | FHWA overall condition: G good, F fair, P poor (lowest of items 58-62). |
| LOWEST_RATING |  |  |
| DECK_AREA |  |  |

## DERIVED_unit_costs.csv
Rows: 553

| Column | Example | Notes |
|---|---|---|
| source_pdf | revere_R-05-015_2026-10-21.pdf |  |
| project_id | 612184 |  |
| project_description | REVERE- BRIDGE REPLACEMENT, R-05-015, RE |  |
| district | 4 |  |
| bid_open_date | 29 Sep 2026 |  |
| item_no | 101. |  |
| quantity | 1.0 |  |
| unit | A |  |
| item_description | CLEARING AND GRUBBING |  |
| office_estimate_unit | 60000.0 | MassDOT engineer's estimate, $ per unit. |
| low_bid_unit | 63880.0 | Low bidder's unit price, $ per unit. |
| avg_other_bids_unit | 66525.0 | Average unit price of the other bidders (where reported). |

## PUBLIC_storm_events.csv
Rows: 6,992

| Column | Example | Notes |
|---|---|---|
| BEGIN_YEARMONTH | 201512 |  |
| BEGIN_DAY | 28 |  |
| BEGIN_TIME | 2200 |  |
| END_YEARMONTH | 201512 |  |
| END_DAY | 29 |  |
| END_TIME | 1900 |  |
| EPISODE_ID | 101391 |  |
| EVENT_ID | 606642 |  |
| STATE | MASSACHUSETTS |  |
| STATE_FIPS | 25 |  |
| YEAR | 2015 |  |
| MONTH_NAME | December |  |
| EVENT_TYPE | Winter Weather |  |
| CZ_TYPE | Z |  |
| CZ_FIPS | 1 |  |
| CZ_NAME | NORTHERN BERKSHIRE |  |
| WFO | ALY |  |
| BEGIN_DATE_TIME | 28-DEC-15 22:00:00 |  |
| CZ_TIMEZONE | EST-5 |  |
| END_DATE_TIME | 29-DEC-15 19:00:00 |  |
| INJURIES_DIRECT | 0 |  |
| INJURIES_INDIRECT | 0 |  |
| DEATHS_DIRECT | 0 |  |
| DEATHS_INDIRECT | 0 |  |
| DAMAGE_PROPERTY | 0.00K |  |
| DAMAGE_CROPS | 0.00K |  |
| SOURCE | Trained Spotter | PUBLIC or SIMULATED. |
| MAGNITUDE | 43.00 |  |
| MAGNITUDE_TYPE | EG |  |
| FLOOD_CAUSE | Heavy Rain |  |
| CATEGORY |  |  |
| TOR_F_SCALE | EF0 |  |
| TOR_LENGTH | 0.48 |  |
| TOR_WIDTH | 200 |  |
| TOR_OTHER_WFO |  |  |
| TOR_OTHER_CZ_STATE |  |  |
| TOR_OTHER_CZ_FIPS |  |  |
| TOR_OTHER_CZ_NAME |  |  |
| BEGIN_RANGE | .51 |  |
| BEGIN_AZIMUTH | W |  |
| BEGIN_LOCATION | NORTHBOROUGH |  |
| END_RANGE | .51 |  |
| END_AZIMUTH | W |  |
| END_LOCATION | NORTHBOROUGH |  |
| BEGIN_LAT | 42.32 |  |
| BEGIN_LON | -71.64 |  |
| END_LAT | 42.32 |  |
| END_LON | -71.64 |  |
| EPISODE_NARRATIVE | A warm front approached the region from  |  |
| EVENT_NARRATIVE | An eighth of an inch of ice accretion oc |  |
| DATA_SOURCE | CSV |  |

## SIMULATED_crews_calendar.csv
Rows: 7

| Column | Example | Notes |
|---|---|---|
| CREW | D6-BRG1 |  |
| DISTRICT | District 6 (Greater Boston) |  |
| CREW_SIZE | 3 |  |
| HOURS_PER_WEEK_AVAILABLE | 100 |  |
| CAN_DO | Joints, deck patching, drains, railing,  |  |
| CANNOT_DO | Structural steel repair, bearing replace |  |
| WINTER_RESTRICTION | No deck concrete or joint work Dec 1 - M |  |
| BOOKED_THROUGH | 2027-01-15 |  |
| SOURCE | SIMULATED | PUBLIC or SIMULATED. |

## SIMULATED_work_orders.csv
Rows: 3,043

| Column | Example | Notes |
|---|---|---|
| WORK_ORDER_ID | WO-B-002041 |  |
| STRUCTURE_NUMBER_008 | B162503D1DOTNBI | NBI Item 8, structure number. MassDOT pattern: BR. DEPT. NO. (6 chars) + BIN (3 chars) + owner/record suffix. Join key across bridge files. |
| BDEPT | B-16-250 |  |
| TOWN | Boston | Town name decoded from PLACE_CODE_004 using Census 2020 county subdivisions. |
| DATE_OPENED | 2021-12-01 |  |
| WORK_TYPE | Sweep deck and remove debris at joints |  |
| CATEGORY | Routine |  |
| CREW | D6-BRG2 |  |
| EST_HOURS | 5 |  |
| STATUS | Closed |  |
| DATE_CLOSED | 2021-12-04 |  |
| ACTUAL_HOURS | 5.4 |  |
| SOURCE | SIMULATED | PUBLIC or SIMULATED. |

## PUBLIC_elements_massachusetts_full_2025.csv
Rows: 24,798

| Column | Example | Notes |
|---|---|---|
| STATE | 25 |  |
| STRUCNUM | A0200128RDOTNBI |  |
| EN | 12 |  |
| TOTALQTY | 3660 |  |
| CS1 | 3560 |  |
| CS2 | 100 |  |
| CS3 | 0 |  |
| CS4 | 0 |  |
| EPN | 12 |  |
