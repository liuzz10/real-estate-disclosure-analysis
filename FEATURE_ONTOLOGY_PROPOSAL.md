# Property Feature Ontology & Extraction Strategy Proposal

Status: **Proposal** (for owner review; `ontology/attribute_ontology.yaml` and `schemas/disclosure.v0.1.schema.json` remain unchanged at `0.1-draft` / `mvp-0.1-draft`).  
Aligned with confirmed decision **D20**: *cross-property comparison and aggregated property intelligence are the primary competitive advantage; optimize for useful, comparable property intelligence per token while preserving material property-specific risks and source-grounded evidence.*

---

## 1. Feature Prioritization Tiers

| Tier | Definition | Extraction & Storage Treatment |
|---|---|---|
| **P0** | High-value, comparable property features suitable for cross-property comparison, cohort benchmarking, and regional aggregation (e.g., roof age/material, WDO Section I cost, HOA monthly fee, NHD hazard flags, major system years, electrical amperage). | **Always extract** atomic `evidence_records` + linked `normalized_attributes` when explicitly stated in supported documents. |
| **P1** | Material property-specific facts and secondary comparable features (e.g., WDO Section II items, specific foundation/plumbing/sewer/water-heater issues, seller-disclosed prior water intrusion or unpermitted work, HOA reserve %/litigation, ownership/rental restrictions). | **Extract** atomic `evidence_records` and link `normalized_attributes` where clean enums/booleans/amounts exist; keep nuanced context in `evidence_records`. |
| **P2** | Low-value, repetitive, administrative, or generic boilerplate (e.g., cosmetic wear, generic maintenance tips, routine agency/advisory prose, signature blocks, standalone Lead-Based Paint booklets per D19). | **Exclude** from MVP extraction and omit from `normalized_attributes`. |

---

## 2. Review of Existing `ontology/attribute_ontology.yaml` (`0.1-draft`)

The current `0.1-draft` ontology contains **13 starter keys**:
- **Property Identity (6)**: `year_built` (P0), `living_area` (P0), `postal_code` (P0), `county` (P0), `property_address` (P1/identifier), `apn` (P1/identifier).
- **Building / Systems (5)**: `roof_age` (P0), `roof_material` (P0), `roof_installation_year` (P0), `hvac_installation_year` (P0), `electrical_panel_amperage` (P0).
- **WDO / Pest (1)**: `termite_section_1_cost` (P0).
- **HOA (1)**: `hoa_monthly_fee` (P0).

### Key Gaps Identified
1. **No natural hazard attributes** (`nhd` reports are `core` but have 0 ontology keys).
2. **No seller-disclosed history attributes** (`tds`/`spq` are `core` but have 0 ontology keys for water intrusion, unpermitted work, structural history, or insurance claims).
3. **No HOA financial health or restriction attributes** beyond `hoa_monthly_fee` (missing special assessments, reserve funded %, litigation, rental restrictions).
4. **Incomplete major systems coverage** (missing water heater age/year, plumbing supply/drain material, sewer lateral inspection/condition, foundation type/issues, solar ownership status).
5. **WDO Section II & repair completion** not captured as structured attributes alongside `termite_section_1_cost`.

---

## 3. Expanded Property Feature Ontology Proposal

> **Global Rules (all keys):**
> - Every attribute must link to an atomic `evidence_id` (`evidence_records`). Never invent values, compute `age` from `installation_year` during extraction, or equate missing evidence with `false` / `"none"`.
> - When a document does not mention a feature, **emit no attribute** (absence of evidence ≠ negative finding).
> - Competing source values (e.g., two reports stating different roof ages) are preserved as separate linked attributes with their own `evidence_id` and `as_of_date`; cross-source resolution belongs to Stage 2/3 intelligence.

### Domain A — Property Identity & Cohort Baseline (Existing `0.1-draft` Review)

| Key | Description | Type & Unit | Tier | Expected Sources | Allowed Values | Normalization Rules | Missing / Unknown | Cross-Property Comparability | Aggregation Limitations |
|---|---|---|---|---|---|---|---|---|---|
| `year_built` | Explicit construction year | `integer`, `year` | **P0** | `property_detail`, `mls`, `nhd`, `home_inspection` | `1800..2100` | 4-digit year only; no effective-year substitution | Omit if unknown | **High** (cohort stratification) | Remodeled homes keep original year_built; note source differences |
| `living_area` | Explicit interior living area | `number`, `sqft` | **P0** | `property_detail`, `mls`, `permit` | `> 0` | Exclude lot area, garage, unfinished basement unless explicitly included | Omit if unknown | **High** (per-sqft normalization) | Assessor vs MLS vs floorplan measurements often differ |
| `postal_code` | 5-digit ZIP code | `text`, `null` | **P0** | `tds`, `nhd`, `preliminary_title`, `home_inspection` | `^\d{5}$` | Strip `+4` extension; preserve leading zeroes | Omit if unknown | **High** (geographic cohort key) | ZIP boundaries cross city/school districts |
| `county` | California county name | `text`, `null` | **P0** | `nhd`, `preliminary_title`, `property_detail` | Non-empty string | Strip `"County"` suffix; never infer from city | Omit if unknown | **High** (regional cohort key) | None if explicitly transcribed |
| `property_address` | Explicit street address | `text`, `null` | **P1** | `tds`, `nhd`, `preliminary_title`, `home_inspection` | Non-empty string | Transcribe from document; never from folder name | Omit if unknown | **Low** (entity ID/dedup only) | PII-sensitive; exclude from public aggregates |
| `apn` | Assessor's Parcel Number | `text`, `null` | **P1** | `preliminary_title`, `nhd`, `property_detail` | Non-empty string | Preserve leading zeroes and dashes | Omit if unknown | **Low** (entity ID/dedup only) | Formatting varies by county |

---

### Domain B — Building Structure & Major Systems

#### 1. `roof_age` *(existing)*
- **Description:** Explicit roof age at report/observation date.
- **Data type & unit:** `number`, `years`
- **Priority:** **P0**
- **Expected source document types:** `home_inspection`, `roof_inspection`, `tds`, `spq`
- **Allowed values:** `>= 0`
- **Normalization rules:** Transcribe stated numeric age (or midpoint only if explicit? Prefer exact/approximate single number; omit vague ranges unless upper/lower policy defined). Set `qualifier: approximate` for `"~20 yrs"` / `"approx. 22"`. Set `as_of_date` to `inspection_date` or `document_date`.
- **Missing / unknown handling:** Omit attribute if unknown or `"unable to determine"`.
- **Cross-property comparability:** **High** — direct driver of CapEx timing and insurance underwriting.
- **Aggregation limitations:** Ages are relative to `as_of_date`; cross-property comparison must account for report date. Partial re-roofs must set `component_scope` (e.g., `"rear_slope"`) so they are not pooled with full-roof age.

#### 2. `roof_material` *(existing)*
- **Description:** Explicit primary roof covering material.
- **Data type & unit:** `enum`, `null`
- **Priority:** **P0**
- **Expected source document types:** `home_inspection`, `roof_inspection`, `tds`, `spq`
- **Allowed values:** `composition_shingle`, `tile`, `metal`, `wood_shake`, `slate`, `built_up`, `membrane`, `concrete_tile`, `clay_tile`
- **Normalization rules:** Map `"asphalt shingle"` / `"comp"` → `composition_shingle`; `"tar and gravel"` → `built_up`; `"TPO"` / `"EPDM"` / `"torch down"` → `membrane`.
- **Missing / unknown handling:** Omit if uninspected or unstated.
- **Cross-property comparability:** **High** — expected lifespan and wildfire/insurance eligibility depend strongly on material.
- **Aggregation limitations:** Multi-material roofs (e.g., pitched tile + flat membrane) produce multiple linked attributes with distinct `component_scope`; aggregation must avoid double-counting one property.

#### 3. `roof_installation_year` *(existing)*
- **Description:** Explicit installation or full replacement year of the roof.
- **Data type & unit:** `integer`, `year`
- **Priority:** **P0**
- **Expected source document types:** `permit`, `tds`, `spq`, `roof_inspection`, `repair_invoice`
- **Allowed values:** `1900..2100`
- **Normalization rules:** Full replacement or original install year only; exclude minor patch/repair years.
- **Missing / unknown handling:** Omit if unknown.
- **Cross-property comparability:** **High** — date-invariant alternative to `roof_age`.
- **Aggregation limitations:** Seller-reported years without permit/invoice verification carry lower certainty than finaled permits.

#### 4. `hvac_installation_year` *(existing)*
- **Description:** Explicit installation year of named HVAC/furnace/condenser equipment.
- **Data type & unit:** `integer`, `year`
- **Priority:** **P0**
- **Expected source document types:** `home_inspection`, `hvac_inspection`, `permit`, `tds`, `spq`
- **Allowed values:** `1900..2100`
- **Normalization rules:** Record per unit using `component_scope` (`"furnace"`, `"ac_condenser"`, `"heat_pump"`); do not merge separate units of different ages.
- **Missing / unknown handling:** Omit if data plate unreadable or unstated.
- **Cross-property comparability:** **High** — key CapEx and refrigerant/efficiency benchmark.
- **Aggregation limitations:** Multi-zone homes have multiple units; aggregation must specify unit scope or use oldest/newest per property.

#### 5. `water_heater_installation_year` *(new)*
- **Description:** Explicit installation or manufacture year of the water heater.
- **Data type & unit:** `integer`, `year`
- **Priority:** **P0**
- **Expected source document types:** `home_inspection`, `plumbing_inspection`, `permit`
- **Allowed values:** `1950..2100`
- **Normalization rules:** Transcribe stated install or serial-decoded manufacture year (`qualifier: reported` or `approximate`); set `component_scope` if multiple units or tankless.
- **Missing / unknown handling:** Omit if unknown.
- **Cross-property comparability:** **High** — standard 8–12 year replacement cycle across nearly all homes.
- **Aggregation limitations:** Manufacture year from serial number can precede installation by 1–2 years.

#### 6. `electrical_panel_amperage` *(existing)*
- **Description:** Explicit main electrical service panel rating.
- **Data type & unit:** `number`, `amp`
- **Priority:** **P0**
- **Expected source document types:** `home_inspection`, `electrical_inspection`, `permit`
- **Allowed values:** `> 0` (typical: `60`, `100`, `125`, `150`, `200`, `400`)
- **Normalization rules:** Main service panel only; exclude subpanels (`component_scope: "main_panel"`).
- **Missing / unknown handling:** Omit if panel inaccessible or rating unstated.
- **Cross-property comparability:** **High** — critical for EV charging, heat pump/solar readiness, and insurance.
- **Aggregation limitations:** Condos may have main service at building level and subpanel in unit; exclude/distinguish condo subpanels in cohort comparisons.

#### 7. `electrical_panel_hazard_brand` *(new)*
- **Description:** Explicit identification of a known high-risk legacy electrical panel brand/type (e.g., Federal Pacific Stab-Lok, Zinsco, Sylvania, knob-and-tube).
- **Data type & unit:** `enum`, `null`
- **Priority:** **P1**
- **Expected source document types:** `home_inspection`, `electrical_inspection`
- **Allowed values:** `federal_pacific`, `zinsco`, `sylvania`, `knob_and_tube`, `aluminum_branch_wiring`, `none_observed`
- **Normalization rules:** Only emit `none_observed` if the inspector explicitly states absence of legacy hazardous wiring/panels; otherwise only emit when explicitly named.
- **Missing / unknown handling:** Omit if not mentioned (never assume `none_observed` from silence).
- **Cross-property comparability:** **Medium** — binary/categorical insurability flag.
- **Aggregation limitations:** Reporting rate depends on inspector diligence; absence of mention cannot be treated as clean panel.

#### 8. `plumbing_supply_material` *(new)*
- **Description:** Explicit primary potable water supply piping material.
- **Data type & unit:** `enum`, `null`
- **Priority:** **P1**
- **Expected source document types:** `home_inspection`, `plumbing_inspection`, `tds`, `spq`
- **Allowed values:** `copper`, `pex`, `galvanized_steel`, `cpvc`, `polybutylene`, `mixed`
- **Normalization rules:** Use `mixed` only when a single source explicitly states mixed supply piping (e.g., `"copper and galvanized"`).
- **Missing / unknown handling:** Omit if concealed/uninspected.
- **Cross-property comparability:** **High** — galvanized/polybutylene strongly affects insurability and repipe CapEx.
- **Aggregation limitations:** Visible piping under sinks may not reflect concealed wall piping.

#### 9. `sewer_lateral_condition` *(new)*
- **Description:** Explicit finding from a sewer lateral scope/inspection or municipal compliance record.
- **Data type & unit:** `enum`, `null`
- **Priority:** **P1**
- **Expected source document types:** `sewer_inspection`, `plumbing_inspection`, `tds`, `spq`, `permit`
- **Allowed values:** `no_defects_noted`, `root_intrusion`, `offset_or_cracked`, `orangeburg_or_cast_iron_deterioration`, `repair_or_replacement_recommended`, `compliant_certificate`
- **Normalization rules:** Map only explicit sewer scope/certificate statements; do not infer from general home inspection unless sewer scope was performed.
- **Missing / unknown handling:** Omit if no sewer scope/record exists.
- **Cross-property comparability:** **Medium** — high-cost Bay Area defect when present, but selection bias exists (sewer scopes are not universal).
- **Aggregation limitations:** Only aggregate over properties where a sewer inspection/record is present.

#### 10. `foundation_type` & `foundation_movement_observed` *(new)*
- **Description:** Explicit foundation construction type (`slab`, `raised_perimeter`, `pier_and_beam`, `mixed`) and whether active/material movement, cracking, or settling was observed by an inspector/engineer.
- **Data type & unit:** `foundation_type`: `enum`, `null`; `foundation_movement_observed`: `boolean`, `null`
- **Priority:** **P1**
- **Expected source document types:** `home_inspection`, `foundation_inspection`, `tds`, `spq`
- **Allowed values:** `foundation_type`: `slab`, `raised_perimeter`, `pier_and_beam`, `post_and_pier`, `mixed`; `foundation_movement_observed`: `true` / `false`
- **Normalization rules:** `foundation_movement_observed: false` only if an inspector/engineer explicitly states no significant settlement/movement observed; hairline shrinkage cracks noted as normal do not force `true` unless flagged as a defect/movement.
- **Missing / unknown handling:** Omit if uninspected or unstated.
- **Cross-property comparability:** **Medium** — useful by age/soil/liquefaction cohort.
- **Aggregation limitations:** Subjective threshold between cosmetic hairline cracks and structural movement; keep raw excerpt linked.

---

### Domain C — Termite & Repair Costs

#### 11. `termite_section_1_cost` *(existing)*
- **Description:** Explicit WDO Section I (active infestation / infection / damage) quoted total cost.
- **Data type & unit:** `number`, `USD`
- **Priority:** **P0**
- **Expected source document types:** `pest_wdo`, `wdo_repair_authorization`
- **Allowed values:** `>= 0` (`0` only when report explicitly states `$0` / no Section I items)
- **Normalization rules:** Capture explicit Section I total only (`amount_scope: total` or `standalone`); exclude line items (`line_item_of_total`), Section II totals, and combined I+II totals. Preserve `as_of_date` = WDO `inspection_date`.
- **Missing / unknown handling:** Omit if `"further inspection"` or `"estimate upon request"` without dollar total.
- **Cross-property comparability:** **High** — standardized California Structural Pest Control Board (SPCB) category.
- **Aggregation limitations:** Quotes exclude items marked `"further inspection"` (e.g., inaccessible subareas/stucco); must not confuse quote with paid completion.

#### 12. `termite_section_2_cost` *(new)*
- **Description:** Explicit WDO Section II (conditions likely to lead to infestation/damage) quoted total cost.
- **Data type & unit:** `number`, `USD`
- **Priority:** **P1**
- **Expected source document types:** `pest_wdo`, `wdo_repair_authorization`
- **Allowed values:** `>= 0`
- **Normalization rules:** Explicit Section II total only; keep strictly separate from Section I.
- **Missing / unknown handling:** Omit if no dollar total is stated.
- **Cross-property comparability:** **Medium-High** — preventive maintenance cost indicator.
- **Aggregation limitations:** Many WDO reports state `"see owner"` or `"bid upon request"` for Section II rather than a dollar figure.

#### 13. `wdo_section_1_present` *(new)*
- **Description:** Whether the WDO report explicitly states Section I findings exist (even when cost is `"further inspection"` or `$0`/unquoted).
- **Data type & unit:** `boolean`, `null`
- **Priority:** **P0**
- **Expected source document types:** `pest_wdo`
- **Allowed values:** `true`, `false`
- **Normalization rules:** `true` if any Section I finding is cited; `false` only if the WDO report explicitly states no Section I findings / `"None"` in Section I.
- **Missing / unknown handling:** Omit if no WDO report or unclear.
- **Cross-property comparability:** **High** — avoids missing properties that have Section I damage without a dollar quote.
- **Aggregation limitations:** Requires a WDO report in the package; cannot be inferred from seller SPQ alone.

#### 14. `quoted_repair_total` *(new — optional/careful)*
- **Description:** Explicit standalone/total repair quote from a contractor/specialist report (non-WDO).
- **Data type & unit:** `number`, `USD`
- **Priority:** **P1**
- **Expected source document types:** `contractor_report`, `roof_inspection`, `foundation_inspection`, `sewer_inspection`, `hvac_inspection`
- **Allowed values:** `>= 0`
- **Normalization rules:** Record only explicit single-report totals with `component_scope` (e.g., `"roof_replacement"`, `"sewer_replacement"`); never sum multiple line items or multiple bids.
- **Missing / unknown handling:** Omit if no explicit quote.
- **Cross-property comparability:** **Low-Medium** (scope varies widely across properties).
- **Aggregation limitations:** Cannot be aggregated across heterogeneous repair scopes without filtering by `component_scope`.

---

### Domain D — HOA Financial Health & Ownership Costs

#### 15. `hoa_monthly_fee` *(existing)*
- **Description:** Explicit recurring monthly HOA assessment.
- **Data type & unit:** `number`, `USD/month`
- **Priority:** **P0**
- **Expected source document types:** `hoa`, `hoa_budget`, `tds`, `spq`, `mls`
- **Allowed values:** `>= 0`
- **Normalization rules:** Convert explicit annual/quarterly recurring dues only if frequency is explicitly stated (prefer verbatim monthly figure; tag `qualifier: approximate` if converted). Exclude special assessments and transfer/move-in fees.
- **Missing / unknown handling:** Omit if no HOA or fee unstated.
- **Cross-property comparability:** **High** — core monthly carrying-cost metric for condos/townhomes/PUDs.
- **Aggregation limitations:** Only comparable within HOA-governed properties (`subject_existence != reported_absent`); amenity coverage (water, roof, insurance) varies by HOA.

#### 16. `hoa_special_assessment_active` & `hoa_special_assessment_amount` *(new)*
- **Description:** Whether a special assessment is currently active, pending, or recently levied, and its explicit dollar amount (per unit).
- **Data type & unit:** `hoa_special_assessment_active`: `boolean`, `null`; `hoa_special_assessment_amount`: `number`, `USD`
- **Priority:** **P1**
- **Expected source document types:** `hoa`, `hoa_budget`, `hoa_minutes`, `spq`
- **Allowed values:** `boolean` (`true`/`false`); `number >= 0`
- **Normalization rules:** Record `false` only if HOA demand/disclosure explicitly states no active or pending special assessments. Keep total-association vs per-unit amounts distinct via `component_scope`.
- **Missing / unknown handling:** Omit if not addressed.
- **Cross-property comparability:** **Medium-High** — major unexpected cash-outflow risk.
- **Aggregation limitations:** Per-unit vs building-wide amounts must never be mixed in averages.

#### 17. `hoa_reserve_funded_percent` *(new)*
- **Description:** Explicit percent-funded ratio from the HOA reserve study or Civil Code §4525 budget/reserve summary.
- **Data type & unit:** `number`, `percent`
- **Priority:** **P0**
- **Expected source document types:** `hoa_reserve_study`, `hoa_budget`, `hoa`
- **Allowed values:** `0..200` (warn if `> 100`)
- **Normalization rules:** Transcribe exact percentage stated in the reserve study/summary; set `as_of_date` to the reserve study effective date.
- **Missing / unknown handling:** Omit if reserve study absent or % funded not stated.
- **Cross-property comparability:** **High** — standard California indicator of HOA capital health and future special-assessment risk.
- **Aggregation limitations:** Reserve studies may be 1–3 years old; compare `as_of_date` across cohorts.

#### 18. `hoa_litigation_pending` *(new)*
- **Description:** Whether the HOA discloses active or pending litigation (as plaintiff or defendant, excluding routine collections if specified).
- **Data type & unit:** `boolean`, `null`
- **Priority:** **P1**
- **Expected source document types:** `hoa_litigation`, `hoa`, `hoa_minutes`, `spq`
- **Allowed values:** `true`, `false`
- **Normalization rules:** `false` only when explicitly stated (`"no pending litigation"`).
- **Missing / unknown handling:** Omit if not addressed.
- **Cross-property comparability:** **High** — directly impacts warrantability and conventional mortgage financing.
- **Aggregation limitations:** Routine assessment-collection suits vs construction-defect suits have very different severity; preserve details in `evidence_records`.

---

### Domain E — Natural Hazard Risks (California NHD)

#### 19. `hazard_flood_zone` *(new)*
- **Description:** Explicit FEMA Special Flood Hazard Area (SFHA) status or flood zone designation.
- **Data type & unit:** `boolean`, `null` (or `hoa`-style `in_special_flood_hazard_area` boolean + optional `text` zone code in evidence)
- **Priority:** **P0**
- **Expected source document types:** `nhd`, `insurance`
- **Allowed values:** `true` (`"IN"` SFHA / Zones A, AE, AO, VE), `false` (`"NOT IN"` SFHA / Zone X)
- **Normalization rules:** Map explicit NHD `"Yes"` / `"In"` Special Flood Hazard Area → `true`; `"No"` / `"Not In"` → `false`.
- **Missing / unknown handling:** Omit if NHD absent or `"unable to determine"`.
- **Cross-property comparability:** **High** — directly determines mandatory flood insurance and regional flood exposure.
- **Aggregation limitations:** Parcel-level vs structure-footprint determinations can differ near zone boundaries.

#### 20. `hazard_fire_vhfhsz` *(new)*
- **Description:** Explicit Very High Fire Hazard Severity Zone (VHFHSZ) or State Responsibility Area (SRA) wildfire designation.
- **Data type & unit:** `boolean`, `null`
- **Priority:** **P0**
- **Expected source document types:** `nhd`, `fire_wildfire`
- **Allowed values:** `true`, `false`
- **Normalization rules:** Map explicit NHD `"IN"` VHFHSZ / SRA → `true`; `"NOT IN"` → `false`.
- **Missing / unknown handling:** Omit if NHD absent.
- **Cross-property comparability:** **High** — primary driver of California FAIR Plan / homeowners insurance non-renewal and AB 38 defensible space rules.
- **Aggregation limitations:** Local vs State Responsibility Area maps update periodically; record `as_of_date` = NHD `document_date`.

#### 21. `hazard_seismic_fault_zone` *(new)*
- **Description:** Explicit Alquist-Priolo Earthquake Fault Zone designation.
- **Data type & unit:** `boolean`, `null`
- **Priority:** **P0**
- **Expected source document types:** `nhd`
- **Allowed values:** `true`, `false`
- **Normalization rules:** Map explicit NHD `"IN"` / `"Yes"` → `true`; `"NOT IN"` / `"No"` → `false`.
- **Missing / unknown handling:** Omit if NHD absent.
- **Cross-property comparability:** **High** — binary statutory geological hazard flag.
- **Aggregation limitations:** None within California NHD-covered parcels.

#### 22. `hazard_seismic_liquefaction` & `hazard_landslide` *(new)*
- **Description:** Explicit California Seismic Hazard Zone designations for liquefaction and earthquake-induced landslide.
- **Data type & unit:** `boolean`, `null`
- **Priority:** **P0** (liquefaction) / **P1** (landslide)
- **Expected source document types:** `nhd`
- **Allowed values:** `true`, `false`
- **Normalization rules:** Map explicit NHD `"IN"` → `true`; `"NOT IN"` → `false`. Note: some California counties/cities are not yet mapped by CGS for liquefaction/landslide — if NHD states `"Not Mapped"`, **omit** rather than setting `false`.
- **Missing / unknown handling:** Omit if `"Not Mapped"` or NHD absent.
- **Cross-property comparability:** **High** — strong regional differentiator (e.g., bayfront/alluvial flats vs hillside).
- **Aggregation limitations:** Unmapped jurisdictions must be excluded from denominators (`not mapped ≠ false`).

---

### Domain F — Seller-Disclosed Property History

#### 23. `seller_disclosed_water_intrusion` *(new)*
- **Description:** Whether the seller explicitly discloses past or present roof/plumbing/window/foundation water intrusion, leaks, or flooding.
- **Data type & unit:** `boolean`, `null`
- **Priority:** **P1**
- **Expected source document types:** `tds`, `spq`, `seller_amendment`
- **Allowed values:** `true` (seller answered Yes / described leak), `false` (seller explicitly answered No to awareness question)
- **Normalization rules:** **Critical guardrail:** `false` records *seller's stated lack of awareness* (`reported_by: seller`, `qualifier: reported`), **never** confirmed physical absence of past leaks.
- **Missing / unknown handling:** Omit if unanswered, `"don't know"`, or exempt seller (`ESD`).
- **Cross-property comparability:** **Medium** — high-signal red flag when `true`, though `false` has under-reporting bias.
- **Aggregation limitations:** Never pool seller `false` with inspector `"no moisture observed"`.

#### 24. `seller_disclosed_unpermitted_work` *(new)*
- **Description:** Whether the seller explicitly discloses room additions, structural modifications, or repairs performed without required building permits or final sign-off.
- **Data type & unit:** `boolean`, `null`
- **Priority:** **P1**
- **Expected source document types:** `tds`, `spq`, `permit`
- **Allowed values:** `true`, `false`
- **Normalization rules:** `true` if seller answers Yes to unpermitted work/alterations; `false` only if explicitly answered No.
- **Missing / unknown handling:** Omit if `"don't know"` or exempt seller.
- **Cross-property comparability:** **Medium-High** — directly impacts appraisal square footage, insurance, and retroactive permitting risk.
- **Aggregation limitations:** Seller lack of knowledge (`false`) does not guarantee permitted status.

#### 25. `seller_disclosed_insurance_claim` *(new)*
- **Description:** Whether the seller or CLUE report explicitly discloses property insurance claims within the past 5 years (or reported period).
- **Data type & unit:** `boolean`, `null`
- **Priority:** **P1**
- **Expected source document types:** `spq`, `insurance_claim`
- **Allowed values:** `true`, `false`
- **Normalization rules:** Keep seller SPQ answer (`reported_by: seller`) distinct from CLUE report records.
- **Missing / unknown handling:** Omit if unanswered or `"don't know"`.
- **Cross-property comparability:** **Medium-High** — affects homeowners insurance underwriting and loss-history surcharges.
- **Aggregation limitations:** Lookback windows (3 vs 5 years) vary by form version.

---

### Domain G — Material Ownership Restrictions & Encumbrances

#### 26. `hoa_rental_restriction` *(new)*
- **Description:** Explicit HOA restriction on leasing/rentals (e.g., rental cap, owner-occupancy waiting period, or full rental prohibition).
- **Data type & unit:** `enum`, `null`
- **Priority:** **P1**
- **Expected source document types:** `ccrs`, `hoa`, `hoa_minutes`, `spq`
- **Allowed values:** `no_restriction_stated`, `rental_cap`, `owner_occupancy_period`, `short_term_rental_ban_only`, `rentals_prohibited`, `other_restriction`
- **Normalization rules:** Map only explicit CC&R/rule/disclosure statements (note: California Civil Code §4741 limits some caps, so preserve verbatim rule text in `evidence_records`).
- **Missing / unknown handling:** Omit if CC&Rs/HOA docs absent or unstated.
- **Cross-property comparability:** **High** — decisive filter for investors and future resale liquidity.
- **Aggregation limitations:** CC&R text may predate CA Civil Code §4741 statutory overrides; do not resolve legal enforceability during extraction.

#### 27. `solar_ownership_status` *(new)*
- **Description:** Explicit ownership/financing status of an existing solar PV system.
- **Data type & unit:** `enum`, `null`
- **Priority:** **P1**
- **Expected source document types:** `solar`, `preliminary_title`, `tds`, `spq`
- **Allowed values:** `owned_free_and_clear`, `leased`, `ppa`, `financed_ucc_lien`, `unknown`
- **Normalization rules:** Only emit when a solar system is stated to exist; UCC-1 financing statement in `preliminary_title` maps to `financed_ucc_lien` (or `leased` if lease UCC is specified).
- **Missing / unknown handling:** Omit if property has no solar system (`subject_existence: reported_absent`).
- **Cross-property comparability:** **High** — leased/PPA/UCC solar creates monthly payment obligations and title transfer friction.
- **Aggregation limitations:** Denominator must be solar-equipped properties only.

#### 28. `easement_or_encroachment_disclosed` *(new)*
- **Description:** Whether a non-standard easement (e.g., shared driveway, private drainage/access, conservation) or encroachment is explicitly disclosed.
- **Data type & unit:** `boolean`, `null`
- **Priority:** **P1**
- **Expected source document types:** `preliminary_title`, `tds`, `spq`
- **Allowed values:** `true`, `false`
- **Normalization rules:** Exclude routine public utility easements (PUE) unless flagged as interfering with structures; set `true` for shared access, drainage, or boundary encroachments.
- **Missing / unknown handling:** Omit if not addressed.
- **Cross-property comparability:** **Medium** — binary flag for title/use complexity; details remain in `evidence_records`.
- **Aggregation limitations:** Title reports list many routine utility/CC&R exceptions; extraction must distinguish routine PUEs from material encroachments/shared easements.

---

## 4. Extraction Strategy & Document Scope Review (Intelligence per Token)

### Core Principles
1. **Extract P0/P1 intelligence per token, not full-document prose:**
   - Do not transcribe boilerplate disclaimers, inspection methodology paragraphs, or generic statutory explanations into `evidence_records`.
   - Prioritize atomic records that either (a) populate a **P0/P1 `normalized_attribute`**, or (b) capture a **material property-specific defect, hazard, restriction, or quoted cost**.
2. **Never equate missing evidence with negative findings:**
   - Missing attributes are **omitted** from `normalized_attributes` (never defaulted to `false` or `0`).
   - Seller `"No"` on awareness questions (`statement_polarity: negates`, `subject_existence: not_addressed`) is preserved with `reported_by: seller` and `qualifier: reported` — never promoted to verified physical absence.
3. **Review of `config/document_scope.yaml` Extraction Scope:**

| Document Type | Current Status | Token Cost | P0/P1 Intelligence Yield | Recommendation |
|---|---|---:|---|---|
| `nhd` (Report / Summary) | `core` (`extract`) | Low–Med | **Very High** (5 P0/P1 hazard flags + county/APN) | Keep `core`; extract from Summary/Statutory Hazard Determination pages first, skip generic hazard glossary pages. |
| `pest_wdo` | `core` (`extract`) | Low–Med | **Very High** (`wdo_section_1_present`, `termite_section_1_cost`, `termite_section_2_cost`) | Keep `core`; high density of structured Section I/II findings and costs. |
| `tds`, `spq`, `avid` | `core` (`extract`) | Low–Med | **High** (seller history, defects, unpermitted work, agent visual findings) | Keep `core`; focus on checked `"Yes"` items, handwritten notes, and material `"No"` answers on key systems. |
| `home_inspection` | `core` (`extract`) | High (40–90 pp) | **Very High** (roof, HVAC, water heater, electrical, plumbing, foundation) | Keep `core`; extract summary + system specs + material defects/limitations; skip generic maintenance tips (P2). |
| `preliminary_title` | `core` (`extract`) | Medium | **Medium-High** (APN, solar UCC liens, non-routine easements/encroachments, tax/assessments) | Keep `core`; skip standard boilerplate title insurance exclusions (P2). |
| `hoa_budget`, `hoa_reserve_study`, `hoa_litigation`, `hoa_insurance` | `core` (`extract`) | Low–Med | **High** (`hoa_monthly_fee`, `hoa_reserve_funded_percent`, special assessments, litigation) | Keep `core`. |
| `hoa_minutes`, `ccrs` | `core` (`extract`) | **Very High** (50–200+ pp) | **Low–Medium** per token (mostly governance boilerplate + routine minutes) | **Review for selective/targeted extraction:** consider keeping `ccrs` and `hoa_minutes` targeted (e.g., rental/pet/parking restrictions, special assessments, litigation, major capital projects) or demoting `ccrs`/`hoa_minutes` to `supplemental` (`metadata_only` unless flagged) if token budget is tight. |
| `supplemental` (roof/sewer/foundation/repair/permit) | `supplemental` (`metadata_only`) | Low | **High when triggered** (e.g., `$15k` sewer/roof quote) | Keep `metadata_only` by default; promote selectively when referenced by a P0/P1 gap or high-severity finding. |
| `ignored` (advisories, receipts, MLS, standalone Lead-Based Paint) | `ignored` (`skip`) | Saved (0 tokens) | **Zero** unique property intelligence | Keep `skip` (confirmed D19). |
