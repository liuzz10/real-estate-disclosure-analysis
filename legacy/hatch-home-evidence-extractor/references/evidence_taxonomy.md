# Evidence Taxonomy

Use this taxonomy for Layer 1 extraction. Keep source facts separate from interpretation.

Each `evidence_record` represents one atomic fact, statement, observation, opinion, recommendation, record, amount, or contract term. Classify each record independently by subject, location/component, statement type, source provenance, source-expressed certainty, source-native classification, and extraction confidence.

## Atomic Evidence

Create separate evidence records for materially distinct claims, even when they appear in one paragraph or table row.

Keep separate:

- observation
- professional opinion
- recommendation
- quote or amount
- authorization
- completed repair
- permit record
- final inspection or clearance
- warranty

Example: if a source says moisture staining was observed and plumber evaluation is recommended, create one `inspector_observation` record for the staining and one `recommendation` record for the plumber evaluation. Connect them with `evidence_relationships` if useful.

Do not merge records merely because they concern the same topic. Merge only when the normalized fact, source meaning, attribution, date, location, component, source certainty, and source-native classification are materially the same.

## Statement Types

Use exactly one `statement_type` per evidence record:

- `seller_report` - seller disclosure, seller questionnaire, seller amendment, or seller statement
- `inspector_observation` - general home inspector observation
- `specialist_observation` - specialist observation, such as roof, pest, sewer, foundation, solar, HVAC, plumbing, or electrical
- `agent_observation` - AVID, agent visual inspection, or agent-authored observation
- `professional_opinion` - professional conclusion stated by a source
- `recommendation` - source recommendation or requested further evaluation
- `quoted_amount` - explicit dollar amount stated by a source
- `hoa_record` - HOA budget, reserve, minutes, insurance, CC&Rs, disclosures
- `title_record` - title report, title exception, vesting, lien, deed of trust, easement
- `public_record` - public or government record
- `permit_record` - permit, final inspection, contractor, remodel, addition record
- `contract_term` - contract, work authorization, loan term, lease, PPA, transfer term
- `mls_statement` - MLS or listing statement
- `nhd_record` - natural hazard disclosure record
- `other` - material evidence that does not fit the above

Preserve seller statements as seller statements. Do not turn a seller's No/Yes answer into an independently verified fact.

## Subject Categories

`category` describes what the evidence is about. It does not describe who said it.

Do not use `seller_disclosures` as a category. A seller statement about water belongs under `water_moisture`; a seller statement about title belongs under `title`, `liens_encumbrances`, or `easements` as appropriate.

Use one primary `category` and one primary `subcategory`. Use `related_topics` for secondary indexing only. If one record needs many unrelated subject categories, split it.

`subcategory` must describe the property subject or factual topic within the category. It must not encode who said it, document type, source form, report classification, transaction workflow, or action status. Put those dimensions in the dedicated fields instead:

- Source or speaker: `statement_type`, `reported_by`, and `sources`
- Report-native labels such as Section I, Section II, safety, repair, or further inspection: `source_classifications`
- Source item or line numbers: `item_number`
- Inspection access or test status: `inspection_status`
- Repair authorizations, completed work, clearances, and estimates: `repair_events`, `quoted_amounts`, `statement_type`, and relationships

Avoid raw `subcategory` values such as `seller_disclosure`, `inspection_report`, `section_i`, `section_ii`, `further_inspection`, `repair_authorization`, `completion`, or `clearance` unless the evidence is explicitly about the existence of that document/status itself and no more specific property subject is available.

Canonical categories:

- `property_identity`
- `structure`
- `foundation`
- `roof_attic`
- `exterior`
- `site`
- `grading_drainage`
- `water_moisture`
- `plumbing`
- `sewer_septic`
- `electrical`
- `hvac`
- `water_heater`
- `windows_doors`
- `interior`
- `appliances`
- `fireplace_chimney`
- `pool_spa`
- `wdo_pest`
- `environmental`
- `lead`
- `asbestos`
- `mold`
- `natural_hazards`
- `seismic`
- `fire_wildfire`
- `solar`
- `utilities`
- `permits_renovations`
- `code_violations`
- `safety_compliance`
- `accessory_structures`
- `adu`
- `boundaries_encroachments`
- `easements`
- `title`
- `liens_encumbrances`
- `taxes_assessments`
- `hoa`
- `insurance`
- `occupancy_tenancy`
- `legal_disputes`
- `neighborhood_nuisances`
- `mls_property_marketing`
- `other`

Use `other` only when material evidence genuinely does not fit. Avoid near-duplicate new categories.

## Common Subcategory Guidance

Use the closest canonical subcategory. Preserve source wording in `raw_source_text`.

### Property Identity

Use `property_identity` for address, APN, legal description, property type, square footage, lot size, room count, year built, zoning, and title vesting when those facts are the subject of the evidence.

### Structure And Foundation

Use `structure` for framing, beams, joists, posts, piers, settlement, floor slope, structural cracks, seismic anchoring, structural alteration, and load-bearing elements.

Use `foundation` when the foundation itself is the primary subject, such as slab, crawlspace foundation, raised foundation, stem walls, foundation cracks, settlement, bolting, or foundation repair.

### Roof / Attic

Use `roof_attic` for roof material, age, condition, leaks, flashing, gutters, ventilation, attic moisture, rafters, access limitations, and roof-mounted solar inspection limitations.

### Exterior, Site, And Drainage

Use `exterior` for siding, trim, stucco, decks, patios, fences, driveways, exterior wood, exterior stairs, and exterior surfaces.

Use `site` for lot conditions, retaining walls, walkways, slopes, hardscape, vegetation, trees, and site improvements.

Use `grading_drainage` for negative grading, drainage discharge, downspouts, surface water, sump systems, pooling, swales, and drainage corrections.

### Water / Moisture

Use `water_moisture` for historical leaks, active leaks, moisture, staining, flooding, water intrusion, dampness, water damage, remediation, and moisture-related mold/fungus facts.

Use `related_topics` such as `plumbing`, `roof_attic`, `bathroom`, `wdo_pest`, or `mold` when they help cross-index the record without changing the primary subject.

### Plumbing, Sewer / Septic, And Water Heater

Use `plumbing` for supply piping, waste piping, valves, fixtures, water pressure, cross-connections, gas piping, corrosion, and plumbing leaks.

Use `sewer_septic` for sewer laterals, cleanouts, main line conditions, septic tanks, leach fields, sewer scopes, root intrusion, offsets, and sewer repair recommendations.

Use `water_heater` for water heater age, model, seismic strapping, TPR valve, venting, leaks, condition, replacement, and permit facts when the water heater is the primary component.

### Electrical And HVAC

Use `electrical` for main panels, subpanels, grounding, bonding, GFCI, AFCI, open grounds, exposed wiring, junction boxes, service capacity, and electrical safety.

Use `hvac` for furnaces, AC, heat pumps, ducts, thermostats, equipment age, fuel type, operating condition, maintenance, refrigerant, and replacement history.

### Windows / Doors, Interior, Appliances, Fireplace / Chimney

Use `windows_doors` for windows, doors, sliders, locks, screens, glazing, egress, and weatherstripping.

Use `interior` for walls, ceilings, floors, stairs, cabinets, counters, interior finishes, and interior damage.

Use `appliances` for included appliances, operation, defects, recalls, or warranty facts.

Use `fireplace_chimney` for fireplaces, chimneys, flues, dampers, gas logs, hearths, and chimney inspection recommendations.

### Pool / Spa

Use `pool_spa` for pools, spas, heaters, pumps, filters, safety barriers, covers, leaks, resurfacing, and pool equipment.

### WDO / Pest

Use `wdo_pest` for termite, beetle, fungus, dry rot, wood damage, infestation, WDO findings, pest-history disclosures, fumigation facts, WDO repair scope, completion facts, or clearance facts.

For WDO/Pest, choose subject-based subcategories such as:

- `pest_history`
- `subterranean_termites`
- `wood_boring_beetles`
- `fungus_damage`
- `dry_rot_damage`
- `wood_damage`
- `vermin_evidence`
- `inspection_limitations`
- `fumigation`
- `wdo_repair_scope`
- `wdo_report_scope`

Do not use WDO report classifications or workflow states as the raw `subcategory`. Avoid values such as `section_i`, `section_ii`, `further_inspection`, `repair_authorization`, `completion`, `clearance`, or `pest_history_disclosure`.

Store WDO Section I/II as `source_classifications` with `scheme: "wdo_section"`. Store WDO "Further Inspection" labels as `source_classifications` with `scheme: "inspection_priority"` and value `"further_inspection"`. Keep item numbers in `item_number`.

For WDO repair authorizations or quotes, set the property-topic subcategory by the affected condition when known, such as `dry_rot_damage` or `wood_damage`; use `wdo_repair_scope` only for aggregate scope/authorization records that cannot be tied to a more specific condition. Use `statement_type: "contract_term"` or `statement_type: "quoted_amount"` as appropriate, and populate `quoted_amounts` / `repair_events` when the schema calls for it.

For seller pest-history answers, use `subcategory: "pest_history"` with `statement_type: "seller_report"` and the appropriate `claim_response`; do not use `pest_history_disclosure`.

Avoid standalone WDO classification-summary evidence when item-level condition records can carry the same source classifications. If the source only provides an aggregate classification table and no item-level details, use `subcategory: "wdo_report_scope"` and preserve the source-native labels in `source_classifications`.

### Environmental, Lead, Asbestos, Mold

Use `environmental` for radon, soil contamination, underground tanks, hazardous substances, environmental reports, and environmental disclosures not covered by more specific categories.

Use `lead`, `asbestos`, or `mold` when that hazard is the primary subject. Do not infer presence or absence beyond what the source states.

### Natural Hazards, Seismic, Fire / Wildfire

Use `natural_hazards` for NHD zone determinations such as flood, dam inundation, landslide, liquefaction, airport influence, and mapped hazard zones.

Use `seismic` for earthquake fault zones, seismic hazard zones, retrofit facts, anchoring, bracing, and earthquake-related disclosures.

Use `fire_wildfire` for fire hazard severity zones, defensible space, wildfire disclosures, insurance-relevant fire facts explicitly stated by a source, and fire safety records.

Extract property-specific findings only.

### Solar And Utilities

Use `solar` for ownership status, lease, PPA, financing, installer, financier, system cost, APR, term, balance, UCC/lien information, permit, final inspection, PTO, warranty, and transfer requirements.

Use `utilities` for water, gas, electric, propane, septic utility, internet, wells, shared utilities, meter facts, utility easements, and service limitations.

### Permits, Renovations, Code, And Safety

Use `permits_renovations` for permit numbers, project scopes, application dates, issue dates, final dates, contractors, remodels, additions, and explicitly disclosed unpermitted work.

Use `code_violations` for cited code violations, correction notices, unresolved permit corrections, and enforcement records.

Use `safety_compliance` for smoke/CO detectors, water heater bracing, pool barriers, egress, handrails, guardrails, safety glazing, and other source-stated safety compliance facts.

Do not infer code compliance from permit existence alone. `permit found` is not the same as `permit finaled`.

### Accessory Structures And ADU

Use `accessory_structures` for detached garages, sheds, workshops, barns, carports, outbuildings, retaining structures, and non-ADU accessory improvements.

Use `adu` for accessory dwelling unit existence, legality, permits, occupancy, kitchen/bath facilities, utility separation, rental status, or ADU-specific restrictions.

### Boundaries, Easements, Title, Liens, Taxes

Use `boundaries_encroachments` for boundary lines, fences, encroachments, surveys, shared walls, shared driveways, and boundary disputes.

Use `easements` for access, utility, drainage, conservation, shared-use, and recorded easement facts.

Use `title` for vested owner, legal description, trust, title exceptions, title conditions, vesting, and title report facts that are not more specific.

Use `liens_encumbrances` for deed of trust, HELOC, mechanics lien, judgment, UCC, solar encumbrance, payoff requirement, recorded lien, or monetary encumbrance.

Use `taxes_assessments` for property taxes, Mello-Roos, PACE, special taxes, direct assessments, HOA assessments when the assessment itself is the subject, and tax records.

Do not determine whether title is clear.

### HOA

Use `hoa` for HOA name, management company, dues, budget, reserve study, reserve balance, percent funded, delinquency, special assessment, proposed assessment, upcoming projects, master insurance, deductibles, litigation, minutes, maintenance responsibilities, rental/pet/parking/architectural restrictions, CC&Rs, and condominium/common-interest records.

The top-level `hoa` object is a normalized convenience section only. Material HOA facts must also appear as source-traceable `evidence_records`.

### Insurance

Use `insurance` for homeowner insurance, HOA master insurance, insurance claims, prior losses, carrier, policy limits, deductibles, policy expiration, cancellation, non-renewal, FAIR Plan, difficulty obtaining insurance when explicitly stated, and insurance-funded repairs.

Do not infer insurability, premium level, or future availability.

### Occupancy, Legal, Neighborhood, MLS

Use `occupancy_tenancy` for leases, tenants, possession, rent-back, occupancy limits, short-term rentals, and tenant notices.

Use `legal_disputes` for lawsuits, claims, notices, disputes, arbitration, neighbor disputes, construction disputes, and unresolved legal matters explicitly stated by a source.

Use `neighborhood_nuisances` for noise, odors, smoke, airports, traffic, local nuisances, neighbor conditions, and neighborhood disclosures.

Use `mls_property_marketing` for listing remarks, MLS facts, marketing claims, included/excluded items, advertised features, and listing history.

## Location And Component

Use `location` as an array. Include only locations supported by the source, such as `garage`, `hall bathroom`, or `crawlspace below hall bathroom`. Use `[]` when location cannot be established.

Use `component` as an array for physical components directly involved, such as `shower`, `subfloor`, `foundation`, `electrical panel`, or `water heater`. Use `[]` when no physical component applies. Do not use `component` for abstract concepts such as liens, natural hazard zones, or legal claims.

Normalize obvious equivalents where practical, but preserve meaningful distinctions.

## Claim Response And Claim Certainty

Use `claim_response` for source-native answers to checkbox or prompt forms:

- `yes`
- `no`
- `unknown`
- `dont_know`
- `not_applicable`
- `not_answered`
- `stated`
- `none`

Use `claim_certainty` for certainty expressed by the original source:

- `confirmed`
- `probable`
- `possible`
- `uncertain`
- `unknown`
- `none`

Do not confuse source certainty with extraction confidence. A clearly extracted uncertain source statement can have `claim_certainty: "possible"` and `extraction_confidence: "high"`.

## Source Classifications And Item Numbers

Use `source_classifications` for source-native labels. Each entry has `scheme` and `value`.

Supported schemes:

- `inspection_priority`
- `wdo_section`
- `condition_label`
- `source_severity`
- `source_status`
- `other`

Preserve the source's classification semantics. Do not translate source classifications into Hatch Home risk scores.

Use `item_number` for WDO items, inspection summary items, contractor estimate lines, repair authorization items, permit corrections, or similar source-native item numbers. Use `"none"` when absent.

## Inspection And Recommendation Status

Use `inspection_status` only when relevant:

- `inspected`
- `partially_inspected`
- `not_inspected`
- `not_tested`
- `inaccessible`
- `not_applicable`
- `unknown`
- `none`

Do not interpret `not_tested` as defective.

A stated limit outranks the examination around it. Where a record reports on a component that was examined and also states that part of it was obstructed, withheld, or disclaimed, the status is `partially_inspected` or `inaccessible`. Disclaimer wording carries a limit: "we make no representation of this area", "not covered by this inspection", "excluded from this report", "unable to determine", "no access was available", and "beyond the scope of this inspection" each record one, though none of them contain the words "not inspected". Filing that sentence in `recommendation` does not record the limit, because coverage is read from `inspection_status` alone.

For recommendation records, use:

- `recommendation` for the source-stated recommendation text
- `specialist_recommended` as a boolean when a specialist is explicitly recommended
- `further_inspection_recommended` as a boolean when further inspection is explicitly recommended

Do not create recommendations based on Hatch Home reasoning.

## Evidence Relationships

Use `evidence_relationships` to connect related atomic evidence without merging it.

Relationship types:

- `supports`
- `references`
- `same_report_item`
- `estimate_for`
- `repair_for`
- `authorization_for`
- `completion_for`
- `permit_for`
- `warranty_for`
- `supersedes`
- `related_to`
- `possible_same_event`

Relationship basis values:

- `explicit`
- `document_cross_reference`
- `same_item_number`
- `inferred_possible`
- `none`

Do not silently conclude two facts are the same event. If they may refer to the same event but the source does not establish that, use `possible_same_event` with `inferred_possible`.

## Repair Events

Use top-level `repair_events` only when the package documents an actual repair, improvement, remediation event, or clearly defined proposed work.

Maintain these distinctions:

- inspection recommendation is not repair performed
- quote is not authorization
- authorization is not completed repair
- invoice is not paid invoice
- seller report of completion is not independently documented completion
- permit issued is not permit finaled
- permit finaled is not evidence that every disclosed condition was repaired
- WDO work authorization is not WDO clearance

Completion statuses:

- `proposed`
- `recommended`
- `quoted`
- `authorized`
- `contracted`
- `reported_completed`
- `completion_documented`
- `partially_completed`
- `not_completed`
- `unknown`
- `none`

## Quoted Amounts

Use `quoted_amounts` only for explicit amounts stated in the package. Do not create AI repair estimates.

Use:

- `financial_status` for quoted, estimated, authorized, contracted, invoiced, paid, credit, allowance, historical cost, contract term, tax, assessment, unknown, or none
- `scope_relationship` for standalone, total, subtotal, line_item_of_total, alternate_option, or unknown
- `parent_amount_id` and `included_in_parent` to prevent double-counting

If an amount is a line item inside a stated total, set `scope_relationship: "line_item_of_total"`, point `parent_amount_id` to the total, and set `included_in_parent: true`.

## Source Differences

Use `source_differences` for material differences across records, but do not resolve them.

Supported `difference_type` values include:

- `inconsistent_values`
- `different_statements`
- `source_discrepancy`
- `date_difference`
- `seller_vs_professional`
- `historical_vs_current`
- `missing_confirmation`
- `unclear`
- `unknown`

Use `temporal_context` and `difference_basis` where helpful. Avoid overusing "contradiction"; a seller's earlier No answer and a later inspection finding may reflect different dates or knowledge states. Keep `resolution` as `"none"` unless the package explicitly resolves the issue.

## Missing Information

Use `missing_information` only when the package itself supports the expectation that a specific item should exist.

Supported `missing_type` values include:

- `referenced_document`
- `referenced_attachment`
- `expected_followup_report`
- `completion_document`
- `clearance_document`
- `permit_record`
- `final_inspection`
- `payoff_document`
- `warranty_document`
- `missing_page`
- `missing_signature`
- `unreadable_document`
- `unresolved_external_link`
- `incomplete_document`
- `other`

Use `expectation_basis` to explain why the package establishes the missing item. Do not flag something merely because it is customary in California transactions.

## Negative Evidence

Extract materially useful negative responses, such as seller reports of no known water intrusion, no known pest history, no liens, inspector reports of no visible leakage at inspection, or NHD statements that the property is outside a mapped hazard zone.

Do not create hundreds of low-value records from every unchecked boilerplate item. Prioritize negative evidence related to water, structure, WDO, title, liens, hazards, HOA, solar, permits, insurance, legal matters, or other material property conditions.

## Attribution In Normalized Facts

Keep attribution in `normalized_fact` where the source/speaker matters.

Correct:

- `Seller reported no known prior water intrusion.`
- `Inspector observed moisture staining below the hall bathroom.`
- `Title report lists a deed of trust recorded against the property.`
- `NHD states the property is not in a mapped flood hazard zone.`
- `HOA minutes record planned balcony repairs.`

Incorrect:

- `There has been no prior water intrusion.`
- `The solar financing is paid off.`
- `The property has clear title.`

## Extraction Confidence

Confidence measures extraction quality only:

- `high` - clear explicit source
- `medium` - some ambiguity, summarized table, or single-source statement
- `low` - poor scan, uncertain OCR, handwriting, incomplete document, or unclear text
