#!/usr/bin/env python3
"""Add the schema 1.2 semantic fields to an existing Layer 1 extraction.

Usage:
    python3 backfill_semantic_fields.py <property_evidence.json> <annotations.json>

`statement_polarity` and `subject_existence` are judgements about how a source
words its statement. They are supplied per record in the annotations file, which
is produced by reading each record's normalized fact and raw source text, and
this script only writes them into place and checks the result.

Why a backfill rather than a re-extraction: the two fields are readable from text
Layer 1 has already captured, so re-reading the PDFs would risk changing the 224
records that are already correct in order to add two fields to each. A backfill
touches nothing else, and the diff is provably limited to the new keys.

Every record must appear in the annotations file. A missing record is an error
rather than a default, because a default would silently mark an unreviewed record
as `describes` / `not_addressed` and those values suppress downstream signals.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

POLARITIES = {"affirms", "negates", "conditional", "describes", "none"}
EXISTENCE = {"reported_present", "reported_absent", "not_addressed"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_path")
    parser.add_argument("annotations_path")
    parser.add_argument("--out", help="Defaults to overwriting the evidence file")
    args = parser.parse_args()

    evidence_path = Path(args.evidence_path)
    annotations_path = Path(args.annotations_path)
    for path in (evidence_path, annotations_path):
        if not path.is_file():
            print(f"error: no such file: {path}", file=sys.stderr)
            return 1

    with evidence_path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    with annotations_path.open(encoding="utf-8") as handle:
        annotations: dict[str, dict[str, str]] = json.load(handle)

    records = data.get("evidence_records") or []
    problems: list[str] = []
    applied = 0

    for record in records:
        evidence_id = str(record.get("evidence_id") or "")
        entry = annotations.get(evidence_id)
        if entry is None:
            problems.append(f"{evidence_id}: no annotation supplied")
            continue

        polarity = str(entry.get("statement_polarity") or "")
        existence = str(entry.get("subject_existence") or "")
        if polarity not in POLARITIES:
            problems.append(f"{evidence_id}: statement_polarity {polarity!r} not in vocabulary")
            continue
        if existence not in EXISTENCE:
            problems.append(f"{evidence_id}: subject_existence {existence!r} not in vocabulary")
            continue

        # A source cannot both state a feature is absent and report examining it.
        inspection = str(record.get("inspection_status") or "").lower()
        if existence == "reported_absent" and inspection in {"inspected", "partially_inspected"}:
            problems.append(
                f"{evidence_id}: reported_absent but inspection_status={inspection}"
            )
            continue

        record["statement_polarity"] = polarity
        record["subject_existence"] = existence
        applied += 1

    extra = sorted(set(annotations) - {str(r.get("evidence_id")) for r in records})
    if extra:
        problems.append(f"annotations for records not in the file: {extra[:5]}")

    if problems:
        print(f"error: {len(problems)} problems", file=sys.stderr)
        for item in problems[:20]:
            print(f"  - {item}", file=sys.stderr)
        return 1

    data["schema_version"] = "1.2"
    out_path = Path(args.out) if args.out else evidence_path
    out_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}: {applied} records annotated, schema_version 1.2")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
