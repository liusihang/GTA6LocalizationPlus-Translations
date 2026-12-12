"""Validate a Schema v1 dataset and report translation coverage warnings."""

import argparse
import csv
from dataclasses import dataclass, field
import io
import math
from pathlib import Path
import sys

from _common import (
    GLOSSARY_HEADER, REPO_ROOT, SCHEMA_VERSION, STATUSES, add_root_arg,
    canonical_locale, check_cue_id, check_string, decode_json, json_text,
    locale_tag, ordered_cue, read_json, read_jsonl, read_utf8,
    state, under, unit_parts,
)


@dataclass
class Unit:
    unit_id: str
    cues: dict = field(default_factory=dict)


@dataclass
class Dataset:
    root: Path
    registry: dict = field(default_factory=dict)
    resources: dict = field(default_factory=dict)
    units: dict = field(default_factory=dict)
    locales: dict = field(default_factory=dict)
    translations: dict = field(default_factory=dict)
    retired_ids: set = field(default_factory=set)
    outdated: list = field(default_factory=list)
    issues: list = field(default_factory=list)

    def report(self, where, message, severity="error"):
        self.issues.append({"severity": severity, "path": str(where), "message": str(message)})

    @property
    def errors(self):
        return sum(issue["severity"] == "error" for issue in self.issues)

    @property
    def warnings(self):
        return len(self.issues) - self.errors

    def metadata_for(self, locale):
        return self.locales.get(locale) or self.registry.get(locale)


def fields(value, required, optional=None):
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    schema = required | (optional or {})
    missing, extra = required.keys() - value.keys(), value.keys() - schema.keys()
    if missing:
        raise ValueError(f"missing fields: {', '.join(sorted(missing))}")
    if extra:
        raise ValueError(f"unexpected fields: {', '.join(sorted(extra))}")
    for key, item in value.items():
        allowed = schema[key]
        if not isinstance(allowed, tuple):
            allowed = (allowed,)
        if type(item) not in allowed:
            expected = " or ".join(kind.__name__ for kind in allowed)
            raise ValueError(f"{key}: expected {expected}")
        if isinstance(item, str):
            try:
                check_string(item)
            except ValueError as exc:
                raise ValueError(f"{key}: {exc}") from exc
    return value


def versioned(value, required):
    fields(value, {"schema_version": int} | required)
    if value["schema_version"] != SCHEMA_VERSION:
        raise ValueError(f"expected schema_version {SCHEMA_VERSION}")
    return value


def read_object(dataset, path, validator):
    try:
        return validator(read_json(path))
    except (OSError, ValueError) as exc:
        dataset.report(path, exc)
        return None


def rows(dataset, path):
    try:
        for number, line in read_jsonl(path):
            where = f"{path}:{number}"
            try:
                yield where, decode_json(line)
            except ValueError as exc:
                dataset.report(where, exc)
    except (OSError, ValueError) as exc:
        dataset.report(path, exc)


def require_strings(items, label):
    for value in items:
        if not isinstance(value, str):
            raise ValueError(f"{label}: expected a list of strings")
        check_string(value)


def require_canonical(tag):
    canonical = canonical_locale(tag)
    if canonical != tag:
        raise ValueError(f"locale spelling must be {canonical!r}, got {tag!r}")
    return tag


def read_registry(dataset):
    registry = under(dataset.root, "config", "locales.json")
    if not registry.exists():
        registry = REPO_ROOT / "config" / "locales.json"
    if not registry.exists():
        return
    obj = read_object(dataset, registry, lambda value: versioned(value, {"locales": dict}))
    if obj is None:
        return
    locales = obj["locales"]
    for tag, row in locales.items():
        try:
            require_canonical(tag)
            fields(row, {"native_name": str, "cps_warn": (int, float)}, {"fallback": list})
            check_string(row["native_name"], nonempty=True)
            cps = row["cps_warn"]
            if cps <= 0 or (isinstance(cps, float) and not math.isfinite(cps)):
                raise ValueError("cps_warn must be a positive finite number")
            fallback = row.get("fallback", [])
            require_strings(fallback, "fallback")
            for other in fallback:
                require_canonical(other)
                if other not in locales or other == tag or other.split("-")[0] != tag.split("-")[0]:
                    raise ValueError(f"fallback must name a different registered locale of the same language: {other!r}")
            if len(fallback) != len(set(fallback)):
                raise ValueError("duplicate fallback locale")
            dataset.registry[tag] = row
        except ValueError as exc:
            dataset.report(f"{registry} ({tag})", exc)
    # Each fallback list is ordered. A cycle would leave consumers without an end.
    def visit(tag, active, visited):
        if tag in active:
            raise ValueError(f"cyclic locale fallback involving {tag!r}")
        if tag in visited:
            return
        for other in dataset.registry.get(tag, {}).get("fallback", []):
            visit(other, active | {tag}, visited)
        visited.add(tag)

    visited = set()
    try:
        for tag in dataset.registry:
            visit(tag, set(), visited)
    except ValueError as exc:
        dataset.report(registry, exc)


def resource_schema(value, rid):
    fields(value, {"schema_version": int, "resource_id": str, "audio_revision": str, "tracks": dict},
           {"track_shards": list})
    if value["schema_version"] != SCHEMA_VERSION:
        raise ValueError(f"expected schema_version={SCHEMA_VERSION}")
    if value["resource_id"] != rid:
        raise ValueError(f"resource_id must match its directory: {rid!r}")
    check_string(value["audio_revision"], nonempty=True, allow_lf=False)
    validate_tracks(value["tracks"])
    shards = value.get("track_shards", [])
    require_strings(shards, "track_shards")
    if len(shards) != len(set(shards)):
        raise ValueError("duplicate track shard")
    for shard in shards:
        if not shard.endswith(".json"):
            raise ValueError(f"track shard must be a .json file: {shard!r}")
    return value


def validate_tracks(tracks):
    if not isinstance(tracks, dict):
        raise ValueError("expected an object keyed by audio_id")
    for audio_id, track in tracks.items():
        check_string(audio_id, nonempty=True, allow_lf=False)
        fields(track, {"title": str, "duration_ms": int, "source_kind": str})
        if track["duration_ms"] <= 0:
            raise ValueError(f"{audio_id!r}: duration_ms must be positive")
    return tracks


def speaker_schema(value):
    versioned(value, {"speakers": dict})
    for slug, row in value["speakers"].items():
        check_string(slug, nonempty=True, allow_lf=False)
        fields(row, {"default_name": str, "description": str})
    return value["speakers"]


def unit_schema(value, unit_id):
    versioned(value, {"unit_id": str, "title": str, "source_language": str,
                      "retired_ids": list})
    if value["unit_id"] != unit_id:
        raise ValueError(f"unit_id must match its path: {unit_id!r}")
    locale_tag(value["source_language"])
    require_strings(value["retired_ids"], "retired_ids")
    for cue_id in value["retired_ids"]:
        check_cue_id(cue_id)
    return value


def cue_schema(cue, tracks, speakers):
    fields(cue, {"cue_id": str, "audio_id": str, "start_ms": int, "end_ms": int,
                 "source_language": str, "speaker": str, "source_text": str,
                 "context": str, "source_rev": int},
           {"max_chars": int, "flags": list})
    check_cue_id(cue["cue_id"])
    locale_tag(cue["source_language"])
    flags = cue.get("flags", [])
    require_strings(flags, "flags")
    check_string(cue["source_text"], nonempty="instrumental" not in flags)
    if "instrumental" in flags and cue["source_text"]:
        raise ValueError("instrumental cue must have an empty source_text")
    check_string(cue["speaker"], allow_lf=False)
    audio_id = cue["audio_id"]
    if audio_id not in tracks:
        raise ValueError(f"audio_id {audio_id!r} is missing from resource tracks")
    if not 0 <= cue["start_ms"] < cue["end_ms"] <= tracks[audio_id]["duration_ms"]:
        raise ValueError(f"invalid timing for {cue['cue_id']}: expected 0 <= start_ms < end_ms <= duration_ms")
    if speakers is not None and cue["speaker"] and cue["speaker"] not in speakers:
        raise ValueError(f"unknown speaker ID: {cue['speaker']!r}")
    if cue["source_rev"] < 1:
        raise ValueError("source_rev must be a positive integer")


def read_catalog(dataset):
    catalog = under(dataset.root, "catalog")
    if not catalog.exists():
        return
    active, retired = {}, {}
    for resource_path in sorted(catalog.iterdir()):
        if not resource_path.is_dir() or resource_path.name.startswith("."):
            continue
        rid = resource_path.name
        resource_file = under(catalog, rid, "resource.json")
        resource = read_object(dataset, resource_file, lambda value: resource_schema(value, rid))
        if resource is None:
            continue
        dataset.resources[rid] = resource
        for shard in resource.get("track_shards", []):
            shard_file = under(catalog, rid, "tracks", shard)
            tracks = read_object(dataset, shard_file, validate_tracks)
            if tracks is not None:
                duplicates = tracks.keys() & resource["tracks"].keys()
                if duplicates:
                    dataset.report(shard_file, f"duplicate audio_id across track shards: {min(duplicates)!r}")
                else:
                    resource["tracks"].update(tracks)
        speaker_file = under(catalog, rid, "speakers.json")
        speakers = read_object(dataset, speaker_file, speaker_schema) if speaker_file.exists() else None
        for group in sorted(resource_path.iterdir()):
            if not group.is_dir() or group.name.startswith("."):
                continue
            under(catalog, rid, group.name)
            for unit_path in sorted(group.iterdir()):
                if not unit_path.is_dir() or unit_path.name.startswith("."):
                    continue
                parts = rid, group.name, unit_path.name
                unit_id = "/".join(parts)
                unit_file = under(catalog, *parts, "unit.json")
                metadata = read_object(dataset, unit_file, lambda value: unit_schema(value, unit_id))
                if metadata is None:
                    continue
                for cue_id in metadata["retired_ids"]:
                    if cue_id in retired:
                        dataset.report(unit_file, f"duplicate retired cue_id {cue_id!r} (first at {retired[cue_id]})")
                    retired[cue_id] = unit_file
                unit = dataset.units[unit_id] = Unit(unit_id)
                cue_file = under(catalog, *parts, "cues.jsonl")
                previous = None
                for where, cue in rows(dataset, cue_file):
                    try:
                        cue_schema(cue, resource["tracks"], speakers)
                        cue_id = cue["cue_id"]
                        if cue_id in active:
                            raise ValueError(f"duplicate cue_id {cue_id!r} (first at {active[cue_id]})")
                        key = ordered_cue(cue)
                        if previous is not None and key < previous:
                            dataset.report(where, "unsorted cues; expected (audio_id, start_ms, end_ms, cue_id)")
                        previous = key
                        active[cue_id] = where
                        unit.cues[cue_id] = cue
                    except ValueError as exc:
                        dataset.report(where, exc)
    for cue_id in sorted(active.keys() & retired.keys()):
        dataset.report(active[cue_id], f"reused retired cue_id {cue_id!r} (retired at {retired[cue_id]})")
    dataset.retired_ids.update(retired)
    expected = {(rid, "resource.json") for rid in dataset.resources}
    expected |= {(rid, "speakers.json") for rid in dataset.resources}
    expected |= {(*unit_parts(unit_id), filename) for unit_id in dataset.units
                 for filename in ("unit.json", "cues.jsonl")}
    for path in sorted(catalog.rglob("*")):
        if path.name in {"resource.json", "speakers.json", "unit.json", "cues.jsonl"}:
            if path.relative_to(catalog).parts not in expected:
                dataset.report(path, "file has no valid catalog resource or unit at this path")


def locale_schema(value, locale):
    versioned(value, {"locale": str, "native_name": str, "maintainers": list, "notes": str})
    if value["locale"] != locale:
        raise ValueError(f"locale must match its directory: {locale!r}")
    check_string(value["native_name"], nonempty=True)
    require_strings(value["maintainers"], "maintainers")
    return value


def translation_schema(row):
    fields(row, {"cue_id": str, "source_rev": int, "text": str, "status": str}, {"note": str})
    check_cue_id(row["cue_id"])
    if row["source_rev"] < 1:
        raise ValueError("source_rev must be a positive integer")
    if row["status"] not in STATUSES:
        raise ValueError(f"invalid status: {row['status']!r}")
    try:
        check_string(row["text"], nonempty=True)
    except ValueError as exc:
        raise ValueError(f"text: {exc}") from exc


def read_translations(dataset):
    l10n = under(dataset.root, "l10n")
    if not l10n.exists():
        return
    for directory in sorted(l10n.iterdir()):
        if not directory.is_dir() or directory.name.startswith("."):
            continue
        try:
            locale = require_canonical(directory.name)
        except ValueError as exc:
            dataset.report(directory, exc)
            continue
        meta_file = under(l10n, locale, "locale.json")
        metadata = read_object(dataset, meta_file, lambda value: locale_schema(value, locale))
        if metadata is not None:
            dataset.locales[locale] = metadata
        cps_warn = dataset.registry.get(locale, {}).get("cps_warn")
        for file in sorted(directory.rglob("*.jsonl")):
            try:
                under(l10n, locale, *file.relative_to(directory).parts)
                unit_id = file.relative_to(directory).with_suffix("").as_posix()
                unit_parts(unit_id)
                if unit_id not in dataset.units:
                    raise ValueError(f"unknown catalog unit: {unit_id!r}")
            except ValueError as exc:
                dataset.report(file, exc)
                continue
            source = dataset.units[unit_id].cues
            positions = {cue_id: index for index, cue_id in enumerate(source)}
            translations = dataset.translations[locale, unit_id] = {}
            previous = -1
            for where, translation in rows(dataset, file):
                try:
                    translation_schema(translation)
                    cue_id = translation["cue_id"]
                    if cue_id in translations:
                        raise ValueError(f"duplicate cue_id {cue_id!r} in translation file")
                    if cue_id not in source:
                        if cue_id not in dataset.retired_ids:
                            raise ValueError(f"unknown cue_id {cue_id!r} for unit {unit_id!r}")
                        translations[cue_id] = translation
                        continue
                    if positions[cue_id] < previous:
                        dataset.report(where, "translations must follow the catalog cue order")
                    previous = positions[cue_id]
                    cue = source[cue_id]
                    if translation["source_rev"] > cue["source_rev"]:
                        raise ValueError(f"{cue_id}: translation source_rev exceeds catalog source_rev")
                    translations[cue_id] = translation
                    if state(cue, translation) == "outdated":
                        dataset.outdated.append(dict(locale=locale, cue_id=cue_id, unit_id=unit_id,
                            source_rev=cue["source_rev"], translation_rev=translation["source_rev"],
                            origin=file.relative_to(dataset.root).as_posix()))
                        dataset.report(where, f"{cue_id}: outdated translation (source_rev "
                                       f"{translation['source_rev']} < {cue['source_rev']})", "warning")
                    if cps_warn is not None:
                        cps = 1000 * len(translation["text"].replace("\n", "")) / (cue["end_ms"] - cue["start_ms"])
                        if cps > cps_warn:
                            dataset.report(where, f"{cue_id}: reading speed {cps:.1f} CPS exceeds {cps_warn}", "warning")
                except ValueError as exc:
                    dataset.report(where, exc)


def read_glossary(dataset):
    glossary = under(dataset.root, "glossary")
    official = under(glossary, "official")
    paths = [*glossary.glob("*.csv"), *official.glob("*.csv")]
    for file in sorted(paths):
        try:
            require_canonical(file.stem)
            under(file.parent, file.name)
            reader = csv.reader(io.StringIO(read_utf8(file), newline=""), strict=True)
            if tuple(next(reader, ())) != GLOSSARY_HEADER:
                raise ValueError(f"invalid glossary CSV header; expected {','.join(GLOSSARY_HEADER)}")
            for row in reader:
                try:
                    if len(row) != len(GLOSSARY_HEADER):
                        raise ValueError("expected five glossary fields")
                    if row[3] not in ("approved", "proposed"):
                        raise ValueError(f"invalid glossary status: {row[3]!r}")
                    for value in row:
                        check_string(value)
                except ValueError as exc:
                    dataset.report(f"{file}:{reader.line_num}", exc)
        except (OSError, ValueError, csv.Error) as exc:
            dataset.report(file, exc)


def validate(root):
    dataset = Dataset(root.resolve())
    if not dataset.root.is_dir():
        dataset.report(dataset.root, "dataset root is not a directory")
        return dataset
    for reader in (read_registry, read_catalog, read_translations, read_glossary):
        try:
            reader(dataset)
        except (OSError, ValueError, RuntimeError) as exc:
            dataset.report(dataset.root, exc)
    return dataset


def print_report(dataset, stream):
    for issue in dataset.issues:
        print(f"{issue['severity']}: {issue['path']}: {issue['message']}", file=stream)
    print(f"{dataset.errors} error(s), {dataset.warnings} warning(s)", file=stream)


def validated(root):
    dataset = validate(root)
    if dataset.errors or dataset.warnings:
        print_report(dataset, sys.stderr)
    if dataset.errors:
        raise ValueError("dataset validation failed")
    return dataset


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    add_root_arg(parser)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--strict-warnings", action="store_true")
    args = parser.parse_args(argv)
    dataset = validate(args.root)
    if args.json:
        print(json_text({"errors": dataset.errors, "warnings": dataset.warnings,
                         "issues": dataset.issues}), end="")
    else:
        print_report(dataset, sys.stdout)
    return int(bool(dataset.errors or (args.strict_warnings and dataset.warnings)))


if __name__ == "__main__":
    raise SystemExit(main())
