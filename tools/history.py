"""Compare accepted data with its previous Git snapshot, without a second checkout."""
from pathlib import PurePosixPath
import subprocess

from _common import decode_json


def git(root, *args, required=True):
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")
    if required:
        result.check_returncode()
    return result.stdout if not result.returncode else None


def prior_file(root, base, path):
    return git(root, "show", f"{base}:./{path}", required=False)


def changed(root, base, *folders):
    git(root, "rev-parse", "--verify", f"{base}^{{commit}}")
    return git(root, "diff", "--no-renames", "--name-only", "--relative", "-z",
               base, "--", *folders).strip("\0").split("\0")


def check_source_history(dataset, base):
    for path in changed(dataset.root, base, "catalog/"):
        parts = PurePosixPath(path).parts
        if len(parts) != 5:
            continue
        previous = prior_file(dataset.root, base, path)
        if previous is None:
            continue
        if parts[-1] == "unit.json":
            for cue_id in decode_json(previous)["retired_ids"]:
                if cue_id not in dataset.retired_ids:
                    raise ValueError(f"{path}: retirement record removed: {cue_id}")
        elif parts[-1] == "cues.jsonl":
            unit = dataset.units.get("/".join(parts[1:-1]))
            for line in previous.splitlines():
                old = decode_json(line)
                cue_id = old["cue_id"]
                current = unit.cues.get(cue_id) if unit else None
                if current is None:
                    if cue_id not in dataset.retired_ids:
                        raise ValueError(f"{path}: {cue_id} removed or moved without a retirement record")
                elif current["source_rev"] < old["source_rev"]:
                    raise ValueError(f"{path}: {cue_id} source_rev decreased")
                elif current["audio_id"] != old["audio_id"]:
                    raise ValueError(f"{path}: {cue_id} reused for a different audio_id")
                elif (current["source_rev"] == old["source_rev"] and
                      any(current[key] != old[key] for key in ("source_text", "source_language", "speaker", "context"))):
                    raise ValueError(f"{path}: {cue_id} source changed without a source_rev increment")


def check_translation_history(dataset, base):
    """Only text/revision edits to active canonical rows require a current source."""
    for path in changed(dataset.root, base, "l10n/"):
        parts = PurePosixPath(path).parts
        if len(parts) != 5 or not path.endswith(".jsonl"):
            continue
        locale, unit_id = parts[1], "/".join(parts[2:]).removesuffix(".jsonl")
        unit = dataset.units.get(unit_id)
        if unit is None:
            continue
        rows = dataset.translations.get((locale, unit_id), {})
        stale_edits = [(cue_id, row) for cue_id, row in rows.items()
                       if cue_id in unit.cues and row["source_rev"] != unit.cues[cue_id]["source_rev"]]
        if not stale_edits:
            continue
        previous = prior_file(dataset.root, base, path) or ""
        old = {row["cue_id"]: (row["source_rev"], row["text"])
               for row in map(decode_json, previous.splitlines())}
        for cue_id, row in stale_edits:
            if old.get(cue_id) != (row["source_rev"], row["text"]):
                raise ValueError(f"{path}: {cue_id}: edited translation requires the current source_rev")
