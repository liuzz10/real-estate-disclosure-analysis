#!/usr/bin/env python3
"""Recover form checkbox answers from a flattened PDF using checkbox geometry.

Why this exists
---------------
Signed disclosure PDFs in these packages are flattened: the AcroForm
``/Btn`` fields and their ``/AS`` appearance states are gone, so a checked box
survives only as a drawn glyph. Plain text extraction then yields a bare
sequence of ``X`` marks with no row or column, and the answers -- which are the
substance of a TDS or SPQ -- cannot be read at all.

The checkbox outlines, however, are still real vector line segments. A mark is
attributed to a box by geometric containment, not by proximity to a label:
on these forms a mark can sit almost equidistant between the "Yes" and "No"
captions (2 pt apart in the TDS), so nearest-label matching is a coin flip
while containment is exact.

Boundaries
----------
This tool reports what the page geometry shows. It does not decide what an
answer means, does not classify anything as a concern, and does not write
evidence records. Its output is reviewed and then transcribed into Layer 1.

It refuses to guess. Any mark that is not contained in a reconstructed box, and
any page that yields no boxes at all (a scan, or a form drawn with characters
rather than lines), is reported as unresolved rather than resolved by fallback.
A caller that sees unresolved marks should treat the document as not decodable
by this method.

Dependency
----------
Requires ``pdfplumber`` (MIT). This lives under ``tools/`` precisely because
``scripts/`` must stay standard-library only: the validate/render pipeline has
to run for anyone with a bare Python, while this acquisition-time helper may
carry a dependency.

    python3 -m pip install pdfplumber
    python3 tools/extract_form_checkboxes.py <file.pdf> [--json out.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

# Checkbox outlines on these forms are ~8 x 10 pt. The range is deliberately
# loose enough for form-to-form variation and tight enough to exclude table
# cells and rule lines.
MIN_BOX_SIDE = 4.5
MAX_BOX_SIDE = 15.0

# A line is treated as axis-aligned when its other dimension is under this.
AXIS_TOLERANCE = 0.8

# Two segments belong to the same box when their ends align within this.
CORNER_TOLERANCE = 1.8

# A mark counts as inside a box when its centre is within the box grown by
# this much, which absorbs glyphs drawn slightly outside their outline.
CONTAINMENT_PADDING = 1.5

# Vertical band used to collect the words making up one form row.
ROW_BAND = 6.0

MAX_PAGES_DEFAULT = 24
"""Default page ceiling.

Checkbox forms in these packages are short: the TDS is 3 pages and the SPQ 5.
The long documents -- CC&Rs, bylaws, a 63-page hazard report -- are prose or
scans and hold no answer checkboxes. ``--max-pages 0`` removes the ceiling.
"""

MAX_BYTES_DEFAULT = 2_000_000
"""Default file-size ceiling, checked before the PDF is opened.

The page ceiling alone is not enough: ``len(pdf.pages)`` walks the page tree and
on an image-heavy document that walk is itself the cost being avoided, so the
ceiling cannot be enforced before paying it. File size is knowable without
parsing anything, and in these packages it separates forms (a few hundred KB)
from scans and prose (megabytes) cleanly. ``--max-bytes 0`` removes it.
"""

# Glyphs used to indicate a checked box.
MARK_GLYPHS = {"X", "x", "☒", "■", "þ", "✓", "✔"}

# Option captions to report alongside a decoded box. Kept generic: these are
# the standard disclosure answer columns, not wording specific to one package.
OPTION_WORDS = {
    "yes", "no", "unknown", "dontknow", "don'tknow", "na", "n/a",
    "notapplicable", "none", "true", "false",
}


def _mid(low: float, high: float) -> float:
    return (low + high) / 2.0


def reconstruct_boxes(page: Any) -> list[dict[str, float]]:
    """Rebuild checkbox rectangles from the page's line segments.

    Flattened forms draw each box as four strokes rather than a ``/Rect``
    annotation, so ``page.rects`` is typically empty and the outlines must be
    reassembled from ``page.lines``.
    """
    verticals: dict[float, list[dict[str, Any]]] = defaultdict(list)
    horizontals: list[dict[str, Any]] = []

    for line in page.lines:
        width = abs(line["x1"] - line["x0"])
        height = abs(line["bottom"] - line["top"])
        if width <= AXIS_TOLERANCE and height > AXIS_TOLERANCE:
            verticals[round(line["x0"], 1)].append(line)
        elif height <= AXIS_TOLERANCE and width > AXIS_TOLERANCE:
            horizontals.append(line)

    boxes: list[dict[str, float]] = []
    seen: set[tuple[int, int, int, int]] = set()
    xs = sorted(verticals)

    for index, left_x in enumerate(xs):
        for right_x in xs[index + 1:]:
            side = right_x - left_x
            if not (MIN_BOX_SIDE <= side <= MAX_BOX_SIDE):
                continue
            for left in verticals[left_x]:
                for right in verticals[right_x]:
                    if abs(left["top"] - right["top"]) > CORNER_TOLERANCE:
                        continue
                    if abs(left["bottom"] - right["bottom"]) > CORNER_TOLERANCE:
                        continue
                    height = left["bottom"] - left["top"]
                    if not (MIN_BOX_SIDE <= height <= MAX_BOX_SIDE):
                        continue
                    top = min(left["top"], right["top"])
                    bottom = max(left["bottom"], right["bottom"])
                    # Require the box to be closed top and bottom, so a pair of
                    # unrelated vertical rules does not read as a checkbox.
                    if not _has_horizontal(horizontals, left_x, right_x, top):
                        continue
                    if not _has_horizontal(horizontals, left_x, right_x, bottom):
                        continue
                    key = (round(left_x), round(right_x), round(top), round(bottom))
                    if key in seen:
                        continue
                    seen.add(key)
                    boxes.append({"x0": left_x, "x1": right_x, "top": top, "bottom": bottom})
    return boxes


def _has_horizontal(horizontals: list[dict[str, Any]], x0: float, x1: float, y: float) -> bool:
    for line in horizontals:
        if abs(_mid(line["top"], line["bottom"]) - y) > CORNER_TOLERANCE:
            continue
        if line["x0"] <= x0 + CORNER_TOLERANCE and line["x1"] >= x1 - CORNER_TOLERANCE:
            return True
    return False


def _row_words(words: list[dict[str, Any]], y: float) -> list[dict[str, Any]]:
    return [w for w in words if abs(_mid(w["top"], w["bottom"]) - y) <= ROW_BAND]


def _option_for_box(row: list[dict[str, Any]], box: dict[str, float]) -> str:
    """Caption belonging to a box: the nearest option word to its right.

    Disclosure forms place the caption immediately after its box, so the
    box-to-caption gap is far smaller than the gap to the next column's
    caption. This reads that layout rather than measuring from the mark, which
    is what makes the result unambiguous.
    """
    candidates = [
        w for w in row
        if w["text"].strip().strip(".:").replace(" ", "").lower() in OPTION_WORDS
        and w["x0"] >= box["x1"] - 1.0
    ]
    if not candidates:
        return "none"
    nearest = min(candidates, key=lambda w: w["x0"] - box["x1"])
    return nearest["text"].strip()


def _item_caption_for_box(row: list[dict[str, Any]], box: dict[str, float],
                          row_boxes: list[dict[str, float]]) -> str:
    """Item name for an inventory checkbox, read from the box's right side.

    Two checkbox layouts appear in these packages. Question rows put the
    question on the left and answer columns ("Yes"/"No") on the right, so the
    caption is an option. Inventory rows -- appliances, utilities, features --
    put a box immediately before each item name and a check means the item is
    present, so the caption is the item itself and the row holds several
    unrelated items. Reading the words between this box and the next box keeps
    those items apart instead of merging the whole row into one label.
    """
    later = [b for b in row_boxes if b["x0"] > box["x1"]]
    right_limit = min((b["x0"] for b in later), default=float("inf"))
    words = [
        w for w in sorted(row, key=lambda w: w["x0"])
        if w["x0"] >= box["x1"] - 1.0 and w["x1"] <= right_limit + 1.0
        and w["text"].strip() not in MARK_GLYPHS
    ]
    return " ".join(w["text"] for w in words).strip(" .:") or "none"


def _row_label(row: list[dict[str, Any]], first_box_x0: float) -> str:
    parts = [w["text"] for w in sorted(row, key=lambda w: w["x0"]) if w["x1"] < first_box_x0]
    label = " ".join(parts).strip()
    # Leader dots pad these forms to the answer columns; they carry no meaning.
    while ".." in label:
        label = label.replace("..", ".")
    return label.strip(" .") or "none"


def _skipped_result(pdf_path: Path, reason: str, page_count: Any = "unknown") -> dict[str, Any]:
    return {
        "file_name": pdf_path.name,
        "tool": "extract_form_checkboxes.py",
        "method": "vector_checkbox",
        "summary": {
            "marks_found": 0, "resolved": 0, "unresolved": 0,
            "conflicting_rows": 0, "pages_with_marks_but_no_boxes": [],
            "page_count": page_count, "skipped": reason, "usable": False,
        },
        "resolved": [], "unresolved": [], "conflicting_rows": [],
    }


def extract(
    pdf_path: Path,
    max_pages: int = MAX_PAGES_DEFAULT,
    max_bytes: int = MAX_BYTES_DEFAULT,
) -> dict[str, Any]:
    try:
        import pdfplumber
    except ImportError:
        raise SystemExit(
            "pdfplumber is required: python3 -m pip install pdfplumber"
        )

    # Checked first because it needs no parsing at all.
    size = pdf_path.stat().st_size
    if max_bytes and size > max_bytes:
        return _skipped_result(
            pdf_path,
            f"{size / 1e6:.1f} MB exceeds the {max_bytes / 1e6:.1f} MB ceiling; "
            f"re-run with --max-bytes 0 to decode it anyway",
        )

    resolved: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    pages_without_boxes: list[int] = []
    skipped_reason = "none"

    with pdfplumber.open(str(pdf_path)) as pdf:
        page_count = len(pdf.pages)
        if max_pages and page_count > max_pages:
            return _skipped_result(
                pdf_path,
                f"{page_count} pages exceeds the {max_pages}-page ceiling; "
                f"re-run with --max-pages 0 to decode it anyway",
                page_count,
            )

        for page_index, page in enumerate(pdf.pages, start=1):
            # Cheapest possible gate first. Line segments come from the page's
            # graphics operators and cost far less than character positioning,
            # and a closed checkbox needs at least four of them. Long scanned or
            # image-heavy documents -- a 120-page CC&Rs here -- have no line
            # work on most pages, so this skips them before any text is decoded.
            if len(page.lines) < 4:
                page.flush_cache()
                continue

            # Only pages that could hold a box pay for character decoding.
            if not any(c.get("text") in MARK_GLYPHS for c in page.chars):
                page.flush_cache()
                continue

            boxes = reconstruct_boxes(page)
            if not boxes:
                # Marks are present but no outline could be closed, so nothing
                # here can be attributed by containment.
                pages_without_boxes.append(page_index)
                page.flush_cache()
                continue

            words = page.extract_words()
            marks = [w for w in words if w["text"].strip() in MARK_GLYPHS]

            for mark in marks:
                cx = _mid(mark["x0"], mark["x1"])
                cy = _mid(mark["top"], mark["bottom"])
                hits = [
                    b for b in boxes
                    if b["x0"] - CONTAINMENT_PADDING <= cx <= b["x1"] + CONTAINMENT_PADDING
                    and b["top"] - CONTAINMENT_PADDING <= cy <= b["bottom"] + CONTAINMENT_PADDING
                ]
                entry = {
                    "page": page_index,
                    "mark": [round(cx, 2), round(cy, 2)],
                    "glyph": mark["text"].strip(),
                }
                if len(hits) != 1:
                    entry["reason"] = "no containing box" if not hits else "overlapping boxes"
                    unresolved.append(entry)
                    continue

                box = hits[0]
                row = _row_words(words, cy)
                row_boxes = sorted(
                    (b for b in boxes if abs(_mid(b["top"], b["bottom"]) - cy) <= ROW_BAND),
                    key=lambda b: b["x0"],
                )
                first_x0 = row_boxes[0]["x0"] if row_boxes else box["x0"]
                option = _option_for_box(row, box)
                layout = "question"
                if option == "none":
                    # No answer column aligned with the box: treat the row as an
                    # inventory list, where the caption to the box's right names
                    # the item and a mark asserts that item is present.
                    option = _item_caption_for_box(row, box, row_boxes)
                    layout = "inventory"

                entry.update({
                    "box": [round(box["x0"], 2), round(box["x1"], 2),
                            round(box["top"], 2), round(box["bottom"], 2)],
                    "layout": layout,
                    "option_label": option,
                    "row_label": _row_label(row, first_x0) if layout == "question" else option,
                    "boxes_in_row": len(row_boxes),
                    "marks_in_row": sum(
                        1 for m in marks if abs(_mid(m["top"], m["bottom"]) - cy) <= ROW_BAND
                    ),
                })
                if option == "none":
                    entry["reason"] = "no caption aligned with box"
                    unresolved.append(entry)
                else:
                    resolved.append(entry)

            # Release this page's cached layout before moving on: pdfplumber
            # retains parsed characters per page, which on a long document grows
            # to hundreds of megabytes.
            page.flush_cache()

    # Same question row, multiple marks: mutually exclusive answers both appear
    # checked. Inventory rows are excluded because several items on one line may
    # each be present, which is not a conflict.
    by_row: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for item in resolved:
        if item.get("layout") == "question":
            by_row[(item["page"], round(item["mark"][1]))].append(item)
    conflicts = [
        {"page": page, "y": y, "options": [i["option_label"] for i in items],
         "row_label": items[0]["row_label"]}
        for (page, y), items in sorted(by_row.items())
        if len(items) > 1
    ]

    total = len(resolved) + len(unresolved)
    return {
        "file_name": pdf_path.name,
        "tool": "extract_form_checkboxes.py",
        "method": "vector_checkbox",
        "summary": {
            "marks_found": total,
            "resolved": len(resolved),
            "unresolved": len(unresolved),
            "conflicting_rows": len(conflicts),
            "pages_with_marks_but_no_boxes": pages_without_boxes,
            "page_count": page_count,
            "skipped": skipped_reason,
            "usable": not unresolved and not pages_without_boxes,
        },
        "resolved": resolved,
        "unresolved": unresolved,
        "conflicting_rows": conflicts,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--json", type=Path, help="Write the full audit record here")
    parser.add_argument(
        "--max-pages", type=int, default=MAX_PAGES_DEFAULT,
        help=f"Refuse documents longer than this (default {MAX_PAGES_DEFAULT}; 0 disables)",
    )
    parser.add_argument(
        "--max-bytes", type=int, default=MAX_BYTES_DEFAULT,
        help=f"Refuse files larger than this (default {MAX_BYTES_DEFAULT}; 0 disables)",
    )
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    if not args.pdf.is_file():
        print(f"not a file: {args.pdf}", file=sys.stderr)
        return 2

    result = extract(args.pdf, max_pages=args.max_pages, max_bytes=args.max_bytes)
    summary = result["summary"]

    if args.json:
        args.json.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not args.quiet:
        print(f"{result['file_name']}")
        if summary.get("skipped", "none") != "none":
            print(f"  skipped: {summary['skipped']}")
            return 1
        print(f"  marks {summary['marks_found']}  resolved {summary['resolved']}  "
              f"unresolved {summary['unresolved']}  conflicting rows {summary['conflicting_rows']}")
        for item in result["resolved"]:
            print(f"  p{item['page']} {item['option_label']:>8s}  <- {item['row_label'][:66]}")
        for item in result["unresolved"]:
            print(f"  p{item['page']} UNRESOLVED ({item['reason']}) at {item['mark']}")
        for row in result["conflicting_rows"]:
            print(f"  p{row['page']} CONFLICT {row['options']} <- {row['row_label'][:50]}")
        if summary["pages_with_marks_but_no_boxes"]:
            print(f"  pages with marks but no reconstructable boxes: "
                  f"{summary['pages_with_marks_but_no_boxes']}")
        print(f"  usable: {summary['usable']}")

    # Non-zero when the page geometry does not support a clean decode, so a
    # caller cannot mistake a partial read for a complete one.
    return 0 if summary["usable"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
