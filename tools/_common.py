"""Shared primitives for the Schema v1 command-line tools."""

import argparse
import gzip
import json
from pathlib import Path
import re
import shutil
import unicodedata

SCHEMA_VERSION = 1
REPO_ROOT = Path(__file__).resolve().parents[1]
BCP47_RE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,3}")
CUE_ID_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,95}")
STATUSES = ("draft", "approved")
STATES = ("approved", "draft", "outdated", "untranslated")
TIERS = ("approved", "community")
GLOSSARY_HEADER = ("source", "target", "context", "status", "note")
SHEET_HEADER = ("cue_id", "timing", "duration_s", "speaker", "context",
                "source_text", "translation", "status", "source_rev")
TRANSLATION_KEYS = ("cue_id", "source_rev", "text", "status", "note")
SRT_TIMING = r"[0-9]{2,}:[0-5][0-9]:[0-5][0-9],[0-9]{3} --> [0-9]{2,}:[0-5][0-9]:[0-5][0-9],[0-9]{3}"


def add_root_arg(parser):
    parser.add_argument("--root", type=Path, default=Path("."),
                        help="dataset root (default: current directory)")


def safe_segment(value):
    if (not value or value in (".", "..") or value[-1] in ". "
            or any(ch in value for ch in '/\\:<>|?*"')
            or re.fullmatch(r"(?i:con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])",
                            value.split(".")[0])):
        raise ValueError(f"unsafe path component: {value!r}")
    check_string(value, allow_lf=False)
    return value


def under(root, *parts):
    """Construct a path within root, including after resolving symlinks."""
    path = root.joinpath(*(safe_segment(part) for part in parts))
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"path escapes dataset root: {path}")
    return path


def unit_parts(unit_id):
    parts = unit_id.split("/")
    if len(parts) != 3:
        raise ValueError(f"expected a resource/group/unit path, got {unit_id!r}")
    return tuple(safe_segment(part) for part in parts)


def locale_tag(value):
    if not BCP47_RE.fullmatch(value):
        raise ValueError(f"invalid BCP-47 locale: {value!r}")
    return value


def canonical_locale(value):
    """Use BCP-47 language, script, and region casing for on-disk names."""
    parts = locale_tag(value).lower().split("-")
    script_or_region = False
    for i, part in enumerate(parts[1:], 1):
        if not script_or_region and part.isalpha() and len(part) == 4:
            parts[i] = part.title()
            script_or_region = True
        elif (not script_or_region or parts[i - 1].istitle()) and (
                (part.isalpha() and len(part) == 2) or
                (part.isdigit() and len(part) == 3)):
            parts[i] = part.upper()
            script_or_region = True
        elif not (part.isalpha() and len(part) == 3 and not script_or_region):
            script_or_region = True
    return "-".join(parts)


def check_cue_id(value):
    if not CUE_ID_RE.fullmatch(value):
        raise ValueError(f"invalid cue_id: {value!r}")


def check_string(value, *, nonempty=False, allow_lf=True):
    if nonempty and not value.strip():
        raise ValueError("must not be empty")
    if any(unicodedata.category(ch) in ("Cc", "Cs") and
           not (allow_lf and ch == "\n") for ch in value):
        raise ValueError("contains disallowed control characters or Unicode surrogates")


def read_utf8(path):
    value = path.read_bytes().decode("utf-8")
    if value.startswith("\ufeff"):
        raise ValueError("UTF-8 BOM is not allowed")
    if "\r" in value:
        raise ValueError("expected LF line endings")
    return value


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")


def decode_json(value):
    return json.loads(value, object_pairs_hook=_json_object,
                      parse_constant=_invalid_constant)


def read_json(path):
    return decode_json(read_utf8(path))


def read_jsonl(path):
    contents = read_utf8(path)
    return enumerate(contents.removesuffix("\n").split("\n") if contents else (), 1)


def json_text(value):
    """Render mappings in their supplied schema field order."""
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def write_json(path, value):
    path.write_text(json_text(value), encoding="utf-8", newline="\n")


def write_jsonl(path, rows, keys):
    contents = "".join(
        json.dumps({key: row[key] for key in keys if key in row},
                   ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
        for row in rows
    )
    path.write_text(contents, encoding="utf-8", newline="\n")


def unpack_auxiliary(root, resource_id, destination):
    filename = safe_segment(resource_id) + ".sqlite"
    source = under(root, "pack-inputs", filename + ".gz")
    target = destination / filename
    with gzip.open(source, "rb") as compressed, target.open("xb") as output:
        shutil.copyfileobj(compressed, output, length=1024 * 1024)
    return target


def ordered_cue(cue):
    return cue["audio_id"], cue["start_ms"], cue["end_ms"], cue["cue_id"]


def state(cue, translation):
    if translation is None:
        return "untranslated"
    if translation["source_rev"] < cue["source_rev"]:
        return "outdated"
    return "untranslated" if translation.get("withdrawn") else translation["status"]


def check_edit_revision(cue_id, submitted, current):
    if submitted != current:
        raise ValueError(f"{cue_id}: source_rev changed or missing; download the current worksheet")


def srt_stamp(ms):
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def srt_text(rows):
    return "".join(
        f"{n}\n{srt_stamp(cue['start_ms'])} --> {srt_stamp(cue['end_ms'])}\n{text}\n\n"
        for n, (cue, text) in enumerate(rows, 1)
    )


def sheet_parser(description):
    parser = argparse.ArgumentParser(description=description)
    add_root_arg(parser)
    parser.add_argument("--unit", required=True, help="resource/group/unit identifier")
    parser.add_argument("--locale", required=True)
    return parser
