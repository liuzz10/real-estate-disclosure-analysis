"""Deterministic structural, manifest, reference, ontology, and semantic validation."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from src import ONTOLOGY_VERSION, SCHEMA_VERSION
from src.ingestion import compute_sha256

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SCHEMA_PATH = ROOT_DIR / "schemas" / "disclosure.v0.1.schema.json"
DEFAULT_ONTOLOGY_PATH = ROOT_DIR / "ontology" / "attribute_ontology.yaml"

NON_SUBJECT_SUBCATEGORY_VALUES = {
    "seller_disclosure",
    "seller_disclosures",
    "inspection_report",
    "wdo_report",
    "pest_history_disclosure",
    "section_i",
    "section_ii",
    "section_1",
    "section_2",
    "further_inspection",
    "repair_authorization",
    "work_authorization",
    "completion",
    "clearance",
    "invoice",
    "estimate",
    "quote",
}

STATED_LIMIT_PHRASES = (
    "make no representation",
    "makes no representation",
    "no representation is made",
    "not covered by this inspection",
    "excluded from this report",
    "excluded from this inspection",
    "beyond the scope of this inspection",
    "outside the scope of this inspection",
    "no access was available",
    "not accessible at the time",
    "was not accessible",
    "could not be inspected",
    "prevented inspection",
    "limited the inspection",
    "limits the inspection",
    "restrict the inspection",
    "restricts the inspection",
    "restricted the inspection",
    "obstructed the inspection",
    "obstructs the inspection",
)


def strict_load_json_text(raw_text: str) -> Any:
    """Parse JSON strictly, rejecting duplicate keys and NaN/Infinity constants."""

    def _reject_dup_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"Duplicate JSON key: {key!r}")
            obj[key] = value
        return obj

    def _reject_nonfinite(token: str) -> Any:
        raise ValueError(f"Non-standard JSON constant not allowed: {token!r}")

    return json.loads(
        raw_text,
        object_pairs_hook=_reject_dup_keys,
        parse_constant=_reject_nonfinite,
    )


def strict_load_json(path: Path) -> Any:
    """Load a JSON file strictly."""
    return strict_load_json_text(path.read_text(encoding="utf-8"))


def _parse_yaml_fallback(raw_text: str) -> dict[str, Any]:
    """Minimal deterministic YAML parser for ontology/attribute_ontology.yaml when PyYAML is absent."""
    result: dict[str, Any] = {}
    attributes: dict[str, dict[str, Any]] = {}
    current_attr: dict[str, Any] | None = None
    in_attributes = False
    in_allowed_values = False
    last_key: str | None = None

    for raw_line in raw_text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()

        if indent == 0:
            in_allowed_values = False
            if stripped == "attributes:":
                in_attributes = True
                result["attributes"] = attributes
                current_attr = None
                last_key = None
            elif ":" in stripped:
                in_attributes = False
                k, v = stripped.split(":", 1)
                val = v.strip()
                result[k.strip()] = None if val == "null" else val
                last_key = k.strip()
        elif indent == 2 and not in_attributes and last_key:
            # Multi-line folded/plain scalar continuation at top level (e.g. policy)
            prev = result.get(last_key) or ""
            result[last_key] = f"{prev} {stripped}".strip()
        elif in_attributes and indent == 2 and stripped.endswith(":"):
            in_allowed_values = False
            attr_name = stripped[:-1].strip()
            current_attr = {}
            attributes[attr_name] = current_attr
            last_key = None
        elif in_attributes and current_attr is not None and indent == 4:
            if stripped == "allowed_values:":
                in_allowed_values = True
                current_attr["allowed_values"] = []
                last_key = "allowed_values"
            elif ":" in stripped:
                in_allowed_values = False
                k, v = stripped.split(":", 1)
                key = k.strip()
                val = v.strip()
                current_attr[key] = None if val == "null" else val
                last_key = key
        elif in_attributes and current_attr is not None and indent >= 4:
            if in_allowed_values and stripped.startswith("- "):
                current_attr["allowed_values"].append(stripped[2:].strip())
            elif last_key and isinstance(current_attr.get(last_key), str):
                current_attr[last_key] = f"{current_attr[last_key]} {stripped}".strip()

    return result


def load_ontology(ontology_path: Path = DEFAULT_ONTOLOGY_PATH) -> dict[str, Any]:
    """Load the YAML attribute ontology using PyYAML if available, else fallback."""
    raw_text = ontology_path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore

        loaded = yaml.safe_load(raw_text)
        if not isinstance(loaded, dict):
            raise ValueError("Ontology root must be a mapping")
        return loaded
    except ImportError:
        return _parse_yaml_fallback(raw_text)


def _is_valid_iso_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def _is_integer(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_schema_fallback(data: Any, schema: dict[str, Any]) -> list[str]:
    """Deterministic Draft 2020-12 subset validator when jsonschema is not installed."""
    errors: list[str] = []
    defs = schema.get("$defs", {})

    def _resolve(subschema: dict[str, Any]) -> dict[str, Any]:
        if "$ref" in subschema:
            ref = subschema["$ref"]
            if ref.startswith("#/$defs/"):
                name = ref.split("/", 2)[2]
                return defs.get(name, {})
        return subschema

    def _check_type(val: Any, expected: str) -> bool:
        if expected == "null":
            return val is None
        if expected == "boolean":
            return isinstance(val, bool)
        if expected == "integer":
            return _is_integer(val)
        if expected == "number":
            return _is_number(val)
        if expected == "string":
            return isinstance(val, str)
        if expected == "array":
            return isinstance(val, list)
        if expected == "object":
            return isinstance(val, dict)
        return True

    def _validate(val: Any, subschema: dict[str, Any], path: str) -> None:
        subschema = _resolve(subschema)

        if "const" in subschema and val != subschema["const"]:
            errors.append(f"{path}: expected constant {subschema['const']!r}, got {val!r}")
            return

        if "enum" in subschema and val not in subschema["enum"]:
            errors.append(f"{path}: {val!r} is not one of {subschema['enum']}")
            return

        if "anyOf" in subschema:
            branch_errs: list[list[str]] = []
            for branch in subschema["anyOf"]:
                saved = list(errors)
                errors.clear()
                _validate(val, branch, path)
                if not errors:
                    errors.extend(saved)
                    return
                branch_errs.append(list(errors))
                errors.clear()
                errors.extend(saved)
            errors.append(f"{path}: does not match anyOf branches ({val!r})")
            return

        if "oneOf" in subschema:
            matches = 0
            saved = list(errors)
            for branch in subschema["oneOf"]:
                errors.clear()
                _validate(val, branch, path)
                if not errors:
                    matches += 1
            errors.clear()
            errors.extend(saved)
            if matches != 1:
                errors.append(f"{path}: expected exactly 1 oneOf match, got {matches} ({val!r})")
                return

        if "type" in subschema:
            allowed_types = (
                subschema["type"] if isinstance(subschema["type"], list) else [subschema["type"]]
            )
            if not any(_check_type(val, t) for t in allowed_types):
                errors.append(f"{path}: expected type {allowed_types}, got {type(val).__name__}")
                return

        if isinstance(val, str):
            if "minLength" in subschema and len(val) < subschema["minLength"]:
                errors.append(f"{path}: string shorter than minLength {subschema['minLength']}")
            if "pattern" in subschema and not re.search(subschema["pattern"], val):
                errors.append(f"{path}: {val!r} does not match pattern {subschema['pattern']!r}")
            if subschema.get("format") == "date" and not _is_valid_iso_date(val):
                errors.append(f"{path}: {val!r} is not a valid YYYY-MM-DD calendar date")

        if _is_number(val):
            if "minimum" in subschema and val < subschema["minimum"]:
                errors.append(f"{path}: {val} < minimum {subschema['minimum']}")

        if isinstance(val, list):
            if "minItems" in subschema and len(val) < subschema["minItems"]:
                errors.append(f"{path}: array length {len(val)} < minItems {subschema['minItems']}")
            if "maxItems" in subschema and len(val) > subschema["maxItems"]:
                errors.append(f"{path}: array length {len(val)} > maxItems {subschema['maxItems']}")
            if subschema.get("uniqueItems"):
                seen_items: list[Any] = []
                for item in val:
                    if item in seen_items:
                        errors.append(f"{path}: duplicate item {item!r} violates uniqueItems")
                        break
                    seen_items.append(item)
            if "items" in subschema:
                for idx, item in enumerate(val):
                    _validate(item, subschema["items"], f"{path}[{idx}]")

        if isinstance(val, dict):
            props = subschema.get("properties", {})
            for req in subschema.get("required", []):
                if req not in val:
                    errors.append(f"{path}: missing required property {req!r}")
            if subschema.get("additionalProperties") is False:
                for key in val:
                    if key not in props:
                        errors.append(f"{path}: unexpected property {key!r}")
            for key, child in val.items():
                if key in props:
                    _validate(child, props[key], f"{path}.{key}")

        if "allOf" in subschema:
            for clause in subschema["allOf"]:
                if "if" in clause and "then" in clause:
                    saved = list(errors)
                    errors.clear()
                    _validate(val, clause["if"], path)
                    if_matched = len(errors) == 0
                    errors.clear()
                    errors.extend(saved)
                    if if_matched:
                        _validate(val, clause["then"], path)
                else:
                    _validate(val, clause, path)

    _validate(data, schema, "$")
    return errors


def validate_json_schema(data: Any, schema_path: Path = DEFAULT_SCHEMA_PATH) -> tuple[list[str], str]:
    """Validate data against JSON Schema Draft 2020-12 with FormatChecker."""
    schema = strict_load_json(schema_path)
    try:
        from jsonschema import Draft202012Validator, FormatChecker  # type: ignore

        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        errors = []
        for error in sorted(validator.iter_errors(data), key=lambda item: list(item.path)):
            location = "$" + "".join(
                f"[{part!r}]" if isinstance(part, int) else f".{part}" for part in error.path
            )
            errors.append(f"{location}: {error.message}")
        return errors, "jsonschema"
    except ImportError:
        return _validate_schema_fallback(data, schema), "stdlib_fallback"


def _stated_limit_phrase(record: dict[str, Any]) -> str:
    haystack = " ".join(
        str(record.get(field) or "")
        for field in ("normalized_fact", "raw_source_text", "recommendation")
    ).lower()
    for phrase in STATED_LIMIT_PHRASES:
        if phrase in haystack:
            return phrase
    return ""


@dataclass(frozen=True)
class ValidationResult:
    structural_status: str  # passed | failed
    coverage_status: str  # complete | partial | unreadable
    errors: list[str]
    warnings: list[str]
    schema_validator: str

    def to_sidecar(
        self,
        *,
        input_json_sha256: str,
        source_sha256: str,
        evidence_ids: list[str],
        attribute_ids: list[str],
    ) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "input_json_sha256": input_json_sha256,
            "source_sha256": source_sha256,
            "structural_status": self.structural_status,
            "coverage_status": self.coverage_status,
            "schema_validator": self.schema_validator,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "evidence_reviews": [
                {
                    "evidence_id": eid,
                    "status": "unverified",
                    "method": None,
                    "reviewer": None,
                    "reviewed_at": None,
                    "reason": "Pending source review.",
                }
                for eid in evidence_ids
            ],
            "attribute_reviews": [
                {
                    "attribute_id": aid,
                    "status": "unverified",
                    "method": None,
                    "reviewer": None,
                    "reviewed_at": None,
                    "reason": "Pending attribute review.",
                }
                for aid in attribute_ids
            ],
        }


def validate_extraction(
    data: Any,
    *,
    trusted_manifest: dict[str, Any] | None = None,
    source_pdf_path: Path | None = None,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    ontology_path: Path = DEFAULT_ONTOLOGY_PATH,
) -> ValidationResult:
    """Run all deterministic structural, manifest, reference, ontology, and semantic checks."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        return ValidationResult(
            structural_status="failed",
            coverage_status="unreadable",
            errors=["Root JSON value must be an object."],
            warnings=[],
            schema_validator="precheck",
        )

    schema_errors, validator_name = validate_json_schema(data, schema_path)
    errors.extend(schema_errors)

    # Reject any boolean pretending to be a numeric value in Python (jsonschema also catches in Draft 2020-12,
    # but double-check explicitly for clarity and safety).
    for idx, attr in enumerate(data.get("normalized_attributes", []) if isinstance(data.get("normalized_attributes"), list) else []):
        if isinstance(attr, dict) and attr.get("value_type") in ("number", "integer"):
            if isinstance(attr.get("value"), bool):
                errors.append(f"normalized_attributes[{idx}].value: boolean is not allowed for {attr.get('value_type')}")

    # Manifest & document_metadata consistency
    file_manifest = data.get("file_manifest") if isinstance(data.get("file_manifest"), dict) else {}
    doc_meta = data.get("document_metadata") if isinstance(data.get("document_metadata"), dict) else {}
    ext_meta = data.get("extraction_metadata") if isinstance(data.get("extraction_metadata"), dict) else {}

    if trusted_manifest is not None:
        tm_fm = trusted_manifest.get("file_manifest", trusted_manifest)
        for key in ("sha256", "file_name", "file_size_bytes", "page_count", "property_id"):
            if file_manifest.get(key) != tm_fm.get(key):
                errors.append(
                    f"file_manifest.{key} ({file_manifest.get(key)!r}) does not match "
                    f"trusted manifest ({tm_fm.get(key)!r})"
                )
        if source_pdf_path is not None:
            if not source_pdf_path.is_file():
                errors.append(f"Source PDF not accessible for byte check: {source_pdf_path}")
            else:
                actual_sha = compute_sha256(source_pdf_path)
                if actual_sha != tm_fm.get("sha256"):
                    errors.append(
                        f"Source PDF bytes changed: actual sha256 {actual_sha} != trusted manifest {tm_fm.get('sha256')}"
                    )

    manifest_pages = file_manifest.get("page_count")
    manifest_fname = file_manifest.get("file_name")
    if _is_integer(manifest_pages) and doc_meta.get("page_count") != manifest_pages:
        errors.append(
            f"document_metadata.page_count ({doc_meta.get('page_count')!r}) != "
            f"file_manifest.page_count ({manifest_pages!r})"
        )
    if manifest_fname and doc_meta.get("file_name") != manifest_fname:
        errors.append(
            f"document_metadata.file_name ({doc_meta.get('file_name')!r}) != "
            f"file_manifest.file_name ({manifest_fname!r})"
        )

    # Coverage consistency
    pages_reviewed_raw = ext_meta.get("pages_reviewed", [])
    unreadable_raw = ext_meta.get("unreadable_pages", [])
    pages_reviewed = [p for p in pages_reviewed_raw if _is_integer(p)] if isinstance(pages_reviewed_raw, list) else []
    unreadable_pages = [p for p in unreadable_raw if _is_integer(p)] if isinstance(unreadable_raw, list) else []

    if len(pages_reviewed) != len(set(pages_reviewed)):
        errors.append("extraction_metadata.pages_reviewed contains duplicate page numbers")
    if len(unreadable_pages) != len(set(unreadable_pages)):
        errors.append("extraction_metadata.unreadable_pages contains duplicate page numbers")

    overlap = sorted(set(pages_reviewed) & set(unreadable_pages))
    if overlap:
        errors.append(f"extraction_metadata: pages_reviewed and unreadable_pages overlap on {overlap}")

    if _is_integer(manifest_pages) and manifest_pages >= 1:
        oob_rev = [p for p in pages_reviewed if p < 1 or p > manifest_pages]
        oob_unr = [p for p in unreadable_pages if p < 1 or p > manifest_pages]
        if oob_rev:
            errors.append(f"extraction_metadata.pages_reviewed out of bounds 1..{manifest_pages}: {oob_rev}")
        if oob_unr:
            errors.append(f"extraction_metadata.unreadable_pages out of bounds 1..{manifest_pages}: {oob_unr}")

    cov_status = ext_meta.get("coverage_status")
    if cov_status == "complete":
        if unreadable_pages:
            errors.append("coverage_status='complete' is inconsistent with non-empty unreadable_pages")
        if _is_integer(manifest_pages) and set(pages_reviewed) != set(range(1, manifest_pages + 1)):
            errors.append(
                f"coverage_status='complete' requires all pages 1..{manifest_pages} in pages_reviewed"
            )
    elif cov_status == "unreadable" and not unreadable_pages:
        errors.append("coverage_status='unreadable' requires at least one page in unreadable_pages")

    # IDs, sources, and semantic consistency
    doc_id = doc_meta.get("document_id")
    evidence_records = data.get("evidence_records", [])
    seen_ev_ids: set[str] = set()
    ev_by_id: dict[str, dict[str, Any]] = {}

    if isinstance(evidence_records, list):
        for idx, rec in enumerate(evidence_records):
            if not isinstance(rec, dict):
                continue
            eid = rec.get("evidence_id")
            if isinstance(eid, str):
                if eid in seen_ev_ids:
                    errors.append(f"Duplicate evidence_id: {eid}")
                seen_ev_ids.add(eid)
                ev_by_id[eid] = rec

            # Sources checks
            sources = rec.get("sources")
            if isinstance(sources, list):
                for s_idx, src in enumerate(sources):
                    if not isinstance(src, dict):
                        continue
                    if src.get("document_id") != doc_id:
                        errors.append(
                            f"{eid or f'evidence[{idx}]'}.sources[{s_idx}]: document_id {src.get('document_id')!r} != {doc_id!r}"
                        )
                    if doc_meta.get("file_name") and src.get("file_name") != doc_meta.get("file_name"):
                        errors.append(
                            f"{eid or f'evidence[{idx}]'}.sources[{s_idx}]: file_name {src.get('file_name')!r} != {doc_meta.get('file_name')!r}"
                        )
                    page = src.get("page")
                    if _is_integer(page):
                        if _is_integer(manifest_pages) and (page < 1 or page > manifest_pages):
                            errors.append(
                                f"{eid or f'evidence[{idx}]'}.sources[{s_idx}]: page {page} out of bounds 1..{manifest_pages}"
                            )
                        if pages_reviewed and page not in pages_reviewed:
                            errors.append(
                                f"{eid or f'evidence[{idx}]'}.sources[{s_idx}]: cited page {page} not in pages_reviewed"
                            )

            # Semantic consistency guardrails
            if rec.get("category") == "seller_disclosures":
                errors.append(f"{eid}: category must describe the subject, not 'seller_disclosures'")

            subcat = str(rec.get("subcategory") or "").strip().lower()
            if subcat in NON_SUBJECT_SUBCATEGORY_VALUES:
                warnings.append(
                    f"{eid}: subcategory {subcat!r} mixes report/workflow metadata with property subject"
                )

            polarity = str(rec.get("statement_polarity") or "").strip().lower()
            existence = str(rec.get("subject_existence") or "").strip().lower()
            inspection = str(rec.get("inspection_status") or "").strip().lower()

            if polarity in ("", "none"):
                errors.append(f"{eid}: statement_polarity must not be unset or 'none' in {SCHEMA_VERSION}")

            if rec.get("statement_type") in {
                "inspector_observation",
                "specialist_observation",
                "professional_opinion",
            } and inspection in ("", "none"):
                warnings.append(f"{eid}: professional record leaves inspection_status unset")

            if existence == "reported_absent" and inspection in {"inspected", "partially_inspected"}:
                errors.append(
                    f"{eid}: subject_existence='reported_absent' contradicts inspection_status={inspection!r}"
                )

            if inspection == "inspected":
                disclaimer = _stated_limit_phrase(rec)
                if disclaimer:
                    errors.append(
                        f"{eid}: inspection_status='inspected' contradicts stated limit ({disclaimer!r})"
                    )

    # Ontology & normalized_attributes checks
    ontology = load_ontology(ontology_path)
    ont_version = ontology.get("version")
    if data.get("ontology_version") != ont_version:
        errors.append(
            f"ontology_version ({data.get('ontology_version')!r}) != ontology file version ({ont_version!r})"
        )
    ont_attrs = ontology.get("attributes", {}) if isinstance(ontology.get("attributes"), dict) else {}

    seen_attr_ids: set[str] = set()
    norm_attrs = data.get("normalized_attributes", [])
    if isinstance(norm_attrs, list):
        for idx, attr in enumerate(norm_attrs):
            if not isinstance(attr, dict):
                continue
            aid = attr.get("attribute_id")
            if isinstance(aid, str):
                if aid in seen_attr_ids:
                    errors.append(f"Duplicate attribute_id: {aid}")
                seen_attr_ids.add(aid)

            ev_id = attr.get("evidence_id")
            if ev_id not in ev_by_id:
                errors.append(f"{aid or f'attribute[{idx}]'}: unknown evidence_id {ev_id!r}")

            key = attr.get("attribute_key")
            if key not in ont_attrs:
                errors.append(f"{aid or f'attribute[{idx}]'}: unknown ontology attribute_key {key!r}")
                continue

            spec = ont_attrs[key]
            expected_type = spec.get("value_type")
            expected_unit = spec.get("unit")
            if attr.get("value_type") != expected_type:
                errors.append(
                    f"{aid}: attribute_key {key!r} expects value_type={expected_type!r}, got {attr.get('value_type')!r}"
                )
            if attr.get("unit") != expected_unit:
                errors.append(
                    f"{aid}: attribute_key {key!r} expects unit={expected_unit!r}, got {attr.get('unit')!r}"
                )

            val = attr.get("value")
            if expected_type == "enum":
                allowed = spec.get("allowed_values", [])
                if val not in allowed:
                    errors.append(
                        f"{aid}: attribute_key {key!r} value {val!r} not in allowed_values {allowed}"
                    )

            # Key-specific deterministic domain checks
            if key == "postal_code" and isinstance(val, str) and not re.match(r"^\d{5}$", val):
                errors.append(f"{aid}: postal_code must be exactly 5 digits, got {val!r}")
            if key in {
                "roof_age",
                "hvac_age",
                "water_heater_age",
                "living_area",
                "termite_section_1_cost",
                "termite_section_2_cost",
                "quoted_repair_total",
                "hoa_monthly_fee",
                "hoa_special_assessment_amount",
                "hoa_reserve_balance",
                "hoa_reserve_funded_percent",
            } and _is_number(val):
                if val < 0:
                    errors.append(f"{aid}: {key} must be nonnegative, got {val}")
            if key == "hoa_reserve_funded_percent" and _is_number(val) and val > 200:
                warnings.append(f"{aid}: hoa_reserve_funded_percent={val} exceeds 200%")
            if key in {"electrical_panel_amperage", "hoa_total_units", "living_area"} and _is_number(val) and val <= 0:
                errors.append(f"{aid}: {key} must be positive, got {val}")
            if key in {"roof_installation_year", "hvac_installation_year", "water_heater_installation_year", "year_built"} and _is_integer(val):
                if val < 1800 or val > 2100:
                    warnings.append(f"{aid}: {key}={val} is outside plausible bounds [1800, 2100]")

            # Cross-check numeric value against linked evidence if explicitly present
            linked_ev = ev_by_id.get(ev_id) if isinstance(ev_id, str) else None
            if linked_ev is not None and _is_number(val):
                ev_num = None
                if _is_number(linked_ev.get("amount")):
                    ev_num = linked_ev.get("amount")
                elif _is_number(linked_ev.get("value")):
                    ev_num = linked_ev.get("value")
                if ev_num is not None and float(ev_num) != float(val):
                    warnings.append(
                        f"{aid}: attribute value {val} differs from linked evidence numeric value {ev_num}"
                    )

    structural_status = "passed" if not errors else "failed"
    coverage_out = cov_status if cov_status in {"complete", "partial", "unreadable"} else "unreadable"
    return ValidationResult(
        structural_status=structural_status,
        coverage_status=coverage_out,
        errors=errors,
        warnings=warnings,
        schema_validator=validator_name,
    )


def validate_file(
    json_path: Path,
    *,
    manifest_path: Path | None = None,
    source_pdf_path: Path | None = None,
    sidecar_out: Path | None = None,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    ontology_path: Path = DEFAULT_ONTOLOGY_PATH,
) -> tuple[ValidationResult, dict[str, Any]]:
    """Load extraction JSON (+ optional manifest) strictly, validate, and optionally write sidecar."""
    raw_bytes = json_path.read_bytes()
    input_json_sha256 = hashlib.sha256(raw_bytes).hexdigest()
    data = strict_load_json_text(raw_bytes.decode("utf-8"))

    trusted_manifest = strict_load_json(manifest_path) if manifest_path is not None else None
    result = validate_extraction(
        data,
        trusted_manifest=trusted_manifest,
        source_pdf_path=source_pdf_path,
        schema_path=schema_path,
        ontology_path=ontology_path,
    )

    if trusted_manifest is not None:
        source_sha = trusted_manifest.get("file_manifest", trusted_manifest).get("sha256", "")
    else:
        source_sha = data.get("file_manifest", {}).get("sha256", "") if isinstance(data, dict) else ""

    evidence_ids = [
        rec.get("evidence_id")
        for rec in (data.get("evidence_records", []) if isinstance(data, dict) else [])
        if isinstance(rec, dict) and isinstance(rec.get("evidence_id"), str)
    ]
    attribute_ids = [
        attr.get("attribute_id")
        for attr in (data.get("normalized_attributes", []) if isinstance(data, dict) else [])
        if isinstance(attr, dict) and isinstance(attr.get("attribute_id"), str)
    ]

    sidecar = result.to_sidecar(
        input_json_sha256=input_json_sha256,
        source_sha256=source_sha,
        evidence_ids=evidence_ids,
        attribute_ids=attribute_ids,
    )
    if sidecar_out is not None:
        sidecar_out.write_text(
            json.dumps(sidecar, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return result, sidecar
