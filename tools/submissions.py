"""Apply community worksheets to a build without rewriting the source checkout."""

import csv
from pathlib import Path
import subprocess
import sys

from _common import under
from import_grouped_sheet import read_submission
from validate import require_canonical


def changed_sheets(root, base):
    result = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AMRT", "-z", base, "HEAD", "--", "submissions/"],
                            cwd=root, capture_output=True, check=True)
    return {Path(name) for name in result.stdout.decode("utf-8").split("\0") if name}


def overlay_submissions(dataset, status, base=None):
    root = dataset.root
    folder = under(root, "submissions")
    if not folder.is_dir():
        return 0
    changed = changed_sheets(root, base) if base else None
    seen = {}
    count = 0
    for worksheet in sorted(folder.rglob("*.tsv")):
        rel = worksheet.relative_to(root)
        try:
            if len(rel.parts) != 3 or worksheet.is_symlink():
                raise ValueError("place worksheets in submissions/<locale>/<original-filename>.tsv")
            under(root, *rel.parts)
            locale = require_canonical(rel.parts[1])
            meta = dataset.metadata_for(locale)
            if meta is None:
                raise ValueError(f"locale {locale!r} is not registered in config/locales.json")
            new_sheet = changed is None or rel in changed
            for unit_id, edits in read_submission(worksheet).items():
                unit = dataset.units.get(unit_id)
                for cue_id, (version, text) in edits.items():
                    cue = unit.cues.get(cue_id) if unit else None
                    if cue is None and not new_sheet and cue_id in dataset.retired_ids:
                        continue
                    if cue is None:
                        raise ValueError(f"{cue_id} does not belong to {unit_id}")
                    if version < cue["source_rev"] and not new_sheet:
                        continue
                    if version != cue["source_rev"]:
                        raise ValueError(f"{cue_id}: source_rev changed; download the current worksheet")
                    key = (locale, cue_id)
                    if key in seen:
                        raise ValueError(f"{cue_id}: also translated in {seen[key]}; keep one submission per cue")
                    seen[key] = rel
                    translations = dataset.translations.setdefault((locale, unit_id), {})
                    old = translations.get(cue_id)
                    row_status = status if new_sheet else "approved"
                    row = {"cue_id": cue_id, "source_rev": version, "text": text, "status": row_status}
                    if old:
                        if old["source_rev"] == version and old["text"] == text and old["status"] == "approved":
                            row = old
                        elif "note" in old:
                            row["note"] = old["note"]
                    translations[cue_id] = row
                    dataset.locales.setdefault(locale, meta)
                    cps = dataset.registry.get(locale, {}).get("cps_warn")
                    if cps is not None:
                        speed = 1000 * len(text.replace("\n", "")) / (cue["end_ms"] - cue["start_ms"])
                        if speed > cps:
                            print(f"warning: {rel}: {cue_id}: reading speed {speed:.1f} CPS exceeds {cps}", file=sys.stderr)
                    count += 1
        except (OSError, ValueError, csv.Error) as exc:
            raise ValueError(f"{rel}: {exc}") from exc
    return count
