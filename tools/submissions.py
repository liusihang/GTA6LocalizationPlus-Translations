"""Apply the explicit, per-cue worksheet override to the canonical l10n baseline."""
from pathlib import Path

from _common import check_edit_revision, under
from history import git, prior_file
from import_grouped_sheet import read_submission
from validate import require_canonical


def is_worksheet_path(rel):
    # One optional category directory, as exported in the worksheet ZIP.
    return len(rel.parts) in (3, 4) and rel.suffix == ".tsv"


def submission_rows(dataset):
    folder = under(dataset.root, "submissions")
    for worksheet in sorted(folder.rglob("*.tsv")):
        rel = worksheet.relative_to(dataset.root)
        if not is_worksheet_path(rel) or worksheet.is_symlink():
            raise ValueError("place worksheets in submissions/<locale>/[<category>/]<filename>.tsv")
        under(dataset.root, *rel.parts)
        locale = require_canonical(rel.parts[1])
        if dataset.metadata_for(locale) is None:
            raise ValueError(f"{rel}: locale {locale!r} is not registered")
        if rel.name == "INDEX.tsv":
            continue
        for unit, edits in read_submission(worksheet).items():
            for cue_id, (version, text) in edits.items():
                yield (locale, cue_id), (unit, version, text), rel


def overlay_submissions(dataset, status, base=None):
    historical = {}
    if base:
        git(dataset.root, "rev-parse", "--verify", f"{base}^{{commit}}")
        for name in git(dataset.root, "ls-tree", "-r", "--name-only", "-z", base, "--",
                        "submissions/").split("\0"):
            rel = Path(name)
            if not is_worksheet_path(rel) or rel.name == "INDEX.tsv":
                continue
            for unit, edits in read_submission(prior_file(dataset.root, base, rel), raw=True).items():
                for cue_id, (version, text) in edits.items():
                    historical[rel.parts[1], cue_id] = (unit, version, text)
    seen = {}
    count = 0
    for key, entry, rel in submission_rows(dataset):
        locale, cue_id = key
        unit_id, version, text = entry
        if key in seen:
            raise ValueError(f"{rel}: {cue_id} also translated in {seen[key]}; keep one submission per cue")
        seen[key] = rel
        unchanged = historical.get(key) == entry
        unit = dataset.units.get(unit_id)
        cue = unit.cues.get(cue_id) if unit else None
        if cue is None:
            if unchanged and cue_id in dataset.retired_ids:
                continue
            raise ValueError(f"{rel}: {cue_id} does not belong to {unit_id}")
        if version != cue["source_rev"]:
            if unchanged and version < cue["source_rev"]:
                dataset.outdated.append(dict(locale=locale, cue_id=cue_id, unit_id=unit_id,
                                             source_rev=cue["source_rev"], translation_rev=version,
                                             origin=rel.as_posix()))
                continue
            try:
                check_edit_revision(cue_id, version, cue["source_rev"])
            except ValueError as exc:
                raise ValueError(f"{rel}: {exc}") from exc
        translations = dataset.translations.setdefault((locale, unit_id), {})
        old = translations.get(cue_id)
        row = {"cue_id": cue_id, "source_rev": version, "text": text or "",
               "status": "approved" if unchanged else status}
        if text is None:
            row["withdrawn"] = True
        if old:
            if old["source_rev"] == version and old["text"] == text and old["status"] == "approved":
                row = old
            elif "note" in old:
                row["note"] = old["note"]
        translations[cue_id] = row
        dataset.locales.setdefault(locale, dataset.metadata_for(locale))
        count += 1
    for locale, cue_id in historical.keys() - seen.keys():
        if cue_id not in dataset.retired_ids:
            raise ValueError(f"{locale}/{cue_id}: keep the row; use operation=clear_translation to withdraw it")
    return count
