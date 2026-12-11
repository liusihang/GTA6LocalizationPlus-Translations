"""Import edited TSV or the cue-tagged SRT format described in export_sheet.py."""

import csv
from pathlib import Path
from itertools import chain
import re

from _common import (CUE_ID_RE, SCHEMA_VERSION, SRT_TIMING, STATUSES, TRANSLATION_KEYS,
                     check_cue_id, check_edit_revision, check_string, sheet_parser, under, unit_parts,
                     write_json, write_jsonl)
from validate import require_canonical, validated

# Use the numbered timing line as the boundary even when an editor removes
# blank separators, changes numbering, or removes a whole cue block.
SRT_BLOCK = re.compile(r"^[0-9]+\n([^\n]*-->[^\n]*)\n", re.MULTILINE)
SRT_TAG = re.compile(rf"\[({CUE_ID_RE.pattern})(?: rev=([1-9][0-9]*))?\]")


def read_tsv(path):
    # Editors can write BOMs and CRLF. Canonical JSONL output is always BOM-free LF.
    with path.open(encoding="utf-8-sig", newline=None) as stream:
        reader = csv.DictReader(stream, dialect="excel-tab", strict=True)
        header = reader.fieldnames or []
        if len(header) != len(set(header)) or not {"cue_id", "translation", "source_rev"} <= set(header):
            raise ValueError("TSV must contain unique cue_id, translation and source_rev columns")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"TSV line {reader.line_num}: row does not match its header")
            revision = row["source_rev"]
            if not row["translation"].strip():
                yield row["cue_id"], row["translation"], None
                continue
            if not re.fullmatch(r"[1-9][0-9]*", revision):
                raise ValueError(f"TSV line {reader.line_num}: invalid source_rev")
            yield row["cue_id"], row["translation"], int(revision)


def read_srt(path):
    contents = path.read_text(encoding="utf-8-sig")
    boundaries = list(SRT_BLOCK.finditer(contents))
    if contents.strip() and (not boundaries or contents[:boundaries[0].start()].strip()):
        raise ValueError("expected a numbered SRT block with standard timestamps")
    for index, boundary in enumerate(boundaries):
        if not re.fullmatch(SRT_TIMING, boundary[1].rstrip(" \t")):
            raise ValueError(f"SRT block {index + 1}: invalid timestamps")
        end = boundaries[index + 1].start() if index + 1 < len(boundaries) else len(contents)
        body = contents[boundary.end():end]
        # Remove the block's terminal newline and separator, preserving the
        # translation's own intentional line breaks.
        body = body.removesuffix("\n\n") if body.endswith("\n\n") else body.removesuffix("\n")
        tag, _, text = body.partition("\n")
        match = SRT_TAG.fullmatch(tag)
        if not match:
            raise ValueError(f"SRT block {index + 1}: expected [cue_id] on its first text line")
        yield match[1], text, int(match[2]) if match[2] else None


def main(argv=None):
    parser = sheet_parser(__doc__)
    parser.add_argument("--in", dest="input", type=Path, required=True)
    parser.add_argument("--format", choices=("auto", "tsv", "srt"), default="auto")
    parser.add_argument("--status", choices=("auto", *STATUSES), default="auto",
                        help="auto preserves unchanged entries and marks edits draft")
    args = parser.parse_args(argv)
    try:
        parts = unit_parts(args.unit)
        locale = require_canonical(args.locale)
        dataset = validated(args.root)
        if args.unit not in dataset.units:
            raise ValueError(f"unknown catalog unit: {args.unit!r}")
        cues = dataset.units[args.unit].cues
        original = dataset.translations.get((locale, args.unit), {})
        merged = original.copy()
        fmt = args.format if args.format != "auto" else args.input.suffix.lower().removeprefix(".")
        if fmt not in ("tsv", "srt"):
            raise ValueError("cannot infer input format; pass --format tsv or srt")
        seen = set()
        read_rows = read_tsv if fmt == "tsv" else read_srt
        for cue_id, text, revision in read_rows(args.input):
            check_cue_id(cue_id)
            if cue_id in seen:
                raise ValueError(f"duplicate cue_id in sheet: {cue_id!r}")
            seen.add(cue_id)
            if not text.strip():
                continue
            check_string(text, nonempty=True)
            old = original.get(cue_id)
            unchanged = old and text == old["text"] and (revision is None or revision == old["source_rev"])
            if unchanged and (args.status == "auto" or cue_id not in cues
                              or old["source_rev"] != cues[cue_id]["source_rev"]):
                continue
            if cue_id not in cues:
                raise ValueError(f"unknown cue_id for {args.unit}: {cue_id!r}")
            check_edit_revision(cue_id, old["source_rev"] if revision is None and unchanged else revision,
                                cues[cue_id]["source_rev"])
            row = {"cue_id": cue_id, "source_rev": cues[cue_id]["source_rev"], "text": text,
                   "status": "draft" if args.status == "auto" else args.status}
            if old and "note" in old:
                row["note"] = old["note"]
            merged[cue_id] = row

        if merged:
            metadata = dataset.metadata_for(locale)
            if metadata is None:
                raise ValueError(f"register {locale!r} in config/locales.json or create its locale.json before importing")
            path = under(dataset.root, "l10n", locale, *parts[:-1], parts[-1] + ".jsonl")
            meta_path = under(dataset.root, "l10n", locale, "locale.json")
            path.parent.mkdir(parents=True, exist_ok=True)
            if not meta_path.exists():
                write_json(meta_path, {"schema_version": SCHEMA_VERSION, "locale": locale,
                                       "native_name": metadata["native_name"], "maintainers": [],
                                       "notes": ""})
            write_jsonl(path, chain((merged[cue_id] for cue_id in cues if cue_id in merged),
                                     (row for cid, row in merged.items() if cid in dataset.retired_ids)),
                        TRANSLATION_KEYS)
            print(f"Saved {len(merged)} translation(s) to {path}")
        else:
            print("No translations to save.")
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(1, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
