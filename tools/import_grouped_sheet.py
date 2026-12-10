"""Import a returned grouped TSV into its canonical translation units as drafts."""

import argparse
from collections import defaultdict
import csv
import io
from pathlib import Path
import re

from _common import (REPO_ROOT, SCHEMA_VERSION, TRANSLATION_KEYS, add_root_arg, check_cue_id,
                     check_string, decode_json, read_json, read_jsonl, under, unit_parts, write_json, write_jsonl)
from validate import require_canonical, translation_schema
from _common import check_edit_revision


def jsonl(path):
    return (decode_json(line) for _, line in read_jsonl(path))


def read_submission(path, *, raw=False):
    edits = defaultdict(dict)
    seen = set()
    required = {"unit_id", "cue_id", "source_rev", "entry_mode", "translation"}
    with (io.StringIO(path.removeprefix("\ufeff"), newline="") if raw else
          path.open(encoding="utf-8-sig", newline="")) as stream:
        reader = csv.DictReader(stream, dialect="excel-tab", strict=True)
        header = reader.fieldnames or []
        if len(header) != len(set(header)) or not required <= set(header):
            raise ValueError("expected an exported grouped TSV with intact headers")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"TSV line {reader.line_num}: row does not match its header")
            text = row["translation"]
            op = (row.get("operation") or "").strip()
            if op not in {"", "set_translation", "clear_translation"}:
                raise ValueError(f"TSV line {reader.line_num}: unknown operation {op!r}")
            if op == "clear_translation":
                if text.strip():
                    raise ValueError("clear_translation requires an empty translation cell")
                text = None
            elif not text.strip():
                if op:
                    raise ValueError("set_translation requires text")
                continue
            if row["entry_mode"] != "translate":
                raise ValueError(f"TSV line {reader.line_num}: translation entered on a context-only row")
            unit_id, cue_id, version = row["unit_id"], row["cue_id"], row["source_rev"]
            unit_parts(unit_id)
            check_cue_id(cue_id)
            if text is not None:
                check_string(text, nonempty=True)
            if not re.fullmatch(r"[1-9][0-9]*", version):
                raise ValueError(f"TSV line {reader.line_num}: invalid source_rev")
            if cue_id in seen:
                raise ValueError(f"TSV line {reader.line_num}: duplicate edited cue {cue_id}")
            seen.add(cue_id)
            edits[unit_id][cue_id] = (int(version), text)
    return edits


def import_submission(root, locale, path):
    edits = read_submission(path)
    if not edits:
        return 0, 0
    locale_root = under(root, "l10n", locale)
    locale_file = under(locale_root, "locale.json")
    locale_data = None
    if not locale_file.exists():
        registry = root / "config/locales.json"
        if not registry.is_file():
            registry = REPO_ROOT / "config/locales.json"
        entry = read_json(registry)["locales"].get(locale)
        if not entry:
            raise ValueError(f"register {locale!r} in config/locales.json before importing")
        locale_data = {"schema_version": SCHEMA_VERSION, "locale": locale,
                       "native_name": entry["native_name"], "maintainers": [], "notes": ""}

    planned = []
    affected = 0
    for unit_id, update in sorted(edits.items()):
        parts = unit_parts(unit_id)
        source = under(root, "catalog", *parts, "cues.jsonl")
        current = {row["cue_id"]: row["source_rev"] for row in jsonl(source)}
        retired = set(read_json(source.with_name("unit.json"))["retired_ids"])
        target = under(locale_root, *parts[:-1], parts[-1] + ".jsonl")
        original = {}
        if target.exists():
            for row in jsonl(target):
                translation_schema(row)
                cue_id = row["cue_id"]
                if cue_id in original or (cue_id not in current and cue_id not in retired) or (cue_id in current and row["source_rev"] > current[cue_id]):
                    raise ValueError(f"invalid existing translation entry for {unit_id}: {cue_id}")
                original[cue_id] = row
        changed = 0
        for cue_id, (version, text) in update.items():
            old = original.get(cue_id)
            if old and old["source_rev"] == version and old["text"] == text:
                continue
            if cue_id not in current:
                raise ValueError(f"{cue_id} does not belong to {unit_id}")
            check_edit_revision(cue_id, version, current[cue_id])
            if text is None:
                if original.pop(cue_id, None) is not None:
                    changed += 1
                continue
            row = {"cue_id": cue_id, "source_rev": version, "text": text, "status": "draft"}
            if old and "note" in old:
                row["note"] = old["note"]
            original[cue_id] = row
            changed += 1
        if changed:
            planned.append((target, [original[cue_id] for cue_id in current if cue_id in original] +
                            [row for cue_id, row in original.items() if cue_id in retired]))
            affected += changed

    if planned and locale_data is not None:
        locale_root.mkdir(parents=True, exist_ok=True)
        write_json(locale_file, locale_data)
    for target, rows in planned:
        target.parent.mkdir(parents=True, exist_ok=True)
        write_jsonl(target, rows, TRANSLATION_KEYS)
    return affected, len(planned)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_root_arg(parser)
    parser.add_argument("--locale", required=True)
    parser.add_argument("--in", dest="infile", type=Path, required=True)
    args = parser.parse_args()
    try:
        changed, units = import_submission(args.root.resolve(), require_canonical(args.locale), args.infile)
        print(f"Saved {changed} draft edit(s) across {units} canonical unit(s).")
    except (OSError, ValueError, KeyError, csv.Error) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
