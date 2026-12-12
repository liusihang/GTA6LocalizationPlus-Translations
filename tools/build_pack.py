"""Build GameSub SQLite packs, drop-in bundles, SRT archives and a release index."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
from heapq import merge
from pathlib import Path
import shutil
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from _common import (SCHEMA_VERSION, STATES, TIERS, add_root_arg, check_string, json_text,
                     ordered_cue, srt_text, state, under, unpack_auxiliary, write_json)
from validate import require_canonical, validated
from history import check_source_history, check_translation_history
from release_updates import DB_FORMAT, UPDATE_FORMAT, generate, hash_row, previous_rows

DEFAULT_REPOSITORY = "liusihang/GTAVI-LocalizationPlus-Translations"
REQUIRED_AUXILIARY = {"npc": "npc_group", "police_unified": "subtitle_sources"}


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def sqlite_identifier(name):
    return '"' + name.replace('"', '""') + '"'


def copy_auxiliary(destination, source, resource, structure):
    """Copy only the auxiliary tables from a trusted, revision-matched local DB."""
    rid = resource["resource_id"]
    family = REQUIRED_AUXILIARY[rid]
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        metadata = dict(db.execute("SELECT key, value FROM meta"))
        if any(metadata.get(key) != resource[key] for key in ("resource_id", "audio_revision")):
            raise ValueError(f"{source}: auxiliary database resource_id or audio_revision does not match catalog")
        tables = [(name, sql) for name, sql in db.execute(
            "SELECT name, sql FROM sqlite_schema WHERE type='table' ORDER BY name"
        ) if name == family or (rid == "npc" and (name.startswith(family + "_") or name == "npc_cue_origin"))]
        if family not in {name for name, _ in tables}:
            raise ValueError(f"{source}: missing required auxiliary table(s): {family}")
        sql_by_name = dict(tables)
        for _, sql in tables:
            destination.execute(sql)
        for name, _ in tables:
            table = sqlite_identifier(name)
            # Generated columns are recreated by the table schema on insertion.
            columns = ", ".join(sqlite_identifier(row[1]) for row in
                                db.execute(f"PRAGMA table_xinfo({table})") if row[6] == 0)
            rows = db.execute(f"SELECT {columns} FROM {table}")
            markers = ", ".join("?" for _ in rows.description)
            def recorded():
                for row in rows:
                    hash_row(structure, row)
                    yield row
            hash_row(structure, (name, sql_by_name[name]))
            destination.executemany(f"INSERT INTO {table} ({columns}) VALUES ({markers})", recorded())
            for sql, in db.execute("SELECT sql FROM sqlite_schema "
                                   "WHERE type='index' AND tbl_name=? AND sql IS NOT NULL "
                                   "ORDER BY name", (name,)):
                hash_row(structure, (sql,))
                destination.execute(sql)


def build_sqlite(path, metadata, entries, auxiliary, resource):
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
        db.execute("CREATE TABLE subtitle_cue(audio_id TEXT, a REAL, b REAL, src TEXT, zh TEXT, speaker TEXT, "
                   "cue_id TEXT NOT NULL, source_rev INTEGER NOT NULL CHECK(source_rev>0))")
        db.execute("CREATE INDEX cue_time ON subtitle_cue(audio_id, a)")
        db.executemany("INSERT INTO meta VALUES (?, ?)", metadata.items())
        structure = hashlib.sha256(b"GameSub subtitle structure 1\n")
        def records():
            for cue, translation in entries:
                row = (cue["audio_id"], cue["start_ms"] / 1000.0, cue["end_ms"] / 1000.0,
                       cue["source_text"], translation, cue["speaker"], cue["cue_id"], cue["source_rev"])
                hash_row(structure, row[:4] + row[5:])
                yield row
        db.executemany("INSERT INTO subtitle_cue VALUES (?, ?, ?, ?, ?, ?, ?, ?)", records())
        db.execute("CREATE UNIQUE INDEX cue_identity ON subtitle_cue(cue_id)")
        if auxiliary is not None:
            copy_auxiliary(db, auxiliary, resource, structure)
        db.executemany("INSERT INTO meta VALUES (?,?)",
                       (("subtitle_db_format", DB_FORMAT), ("structure_sha256", structure.hexdigest())))
        db.commit()
        db.execute("VACUUM")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError(f"{path.name}: SQLite integrity check failed")


def zip_info(name):
    # A fixed timestamp also makes ZIP digests independent of build time.
    info = ZipInfo(name)
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.compress_type = ZIP_DEFLATED
    return info


def zip_member(archive, name, contents):
    archive.writestr(zip_info(name), contents)


def zip_file(archive, name, path):
    info = zip_info(name)
    info.file_size = path.stat().st_size
    with path.open("rb") as source, archive.open(info, "w") as member:
        shutil.copyfileobj(source, member, length=1024 * 1024)


def release_descriptor(path, args):
    filename = quote(path.name)
    if args.base_url:
        url = f"{args.base_url.rstrip('/')}/{filename}"
    elif args.release_tag:
        url = f"https://github.com/{args.repo_slug}/releases/download/{quote(args.release_tag, safe='')}/{filename}"
    else:
        url = ""
    return {"filename": path.name, "url": url, "sha256": checksum(path), "bytes": path.stat().st_size}


def subtitle_entries(dataset, locale, units):
    coverage = dict.fromkeys((*STATES, "total"), 0)
    entries = {}
    for unit in units:
        translations = dataset.translations.get((locale, unit.unit_id), {})
        entries[unit.unit_id] = lines = []
        for cue_id, cue in unit.cues.items():
            row = translations.get(cue_id)
            effective = state(cue, row)
            coverage[effective] += 1
            coverage["total"] += 1
            lines.append((cue, row["text"] if row else "", effective))
    return entries, coverage


def selected_locales(dataset, selection):
    if selection is None:
        locales = sorted(dataset.locales)
    else:
        locales = sorted({require_canonical(value.strip()) for value in selection.split(",")})
    for locale in locales:
        if dataset.metadata_for(locale) is None:
            raise ValueError(f"unknown locale: {locale!r}")
    if not locales:
        raise ValueError("no locales to build; add a locale.json or select registered --locales")
    return locales


def build(dataset, args):
    previous = previous_rows(args.previous_dir)
    if args.locales is None:
        for locale, _, _ in previous:
            meta = dataset.metadata_for(locale)
            if meta is not None:
                dataset.locales.setdefault(locale, meta)
    locales = selected_locales(dataset, args.locales)
    units_by_resource = {rid: [] for rid in dataset.resources}
    for unit_id, unit in sorted(dataset.units.items()):
        units_by_resource[unit_id.split("/")[0]].append(unit)
    if not units_by_resource:
        raise ValueError("no catalog resources to build")
    auxiliary = {}
    for rid in units_by_resource.keys() & REQUIRED_AUXILIARY.keys():
        if args.aux_dir is None:
            raise ValueError(f"{rid} requires pack-inputs/{rid}.sqlite.gz or --aux-dir")
        auxiliary[rid] = under(args.aux_dir, rid + ".sqlite")
        if not auxiliary[rid].is_file():
            raise ValueError(f"missing auxiliary database: {auxiliary[rid]}")

    index = {"schema_version": SCHEMA_VERSION,
             "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "repository": args.repo_slug, "release_tag": args.release_tag, "packs": []}
    if args.updates:
        index.update(update_format=UPDATE_FORMAT, minimum_player_api=1,
                     locale_fallbacks={tag: row.get("fallback", []) for tag, row in dataset.registry.items()})
    tiers = TIERS if args.tier == "both" else (args.tier,)
    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".packs-", dir=args.out) as staging:
        output = Path(staging)
        for locale in locales:
            native_name = dataset.metadata_for(locale)["native_name"]
            prepared = {rid: subtitle_entries(dataset, locale, units)
                        for rid, units in sorted(units_by_resource.items())
                        if not args.translated_resources_only or
                        any((locale, rid, tier) in previous for tier in tiers) or
                        any(dataset.translations.get((locale, unit.unit_id)) for unit in units)}
            if not prepared:
                raise ValueError(f"no resources selected for {locale}")
            for tier in tiers:
                suffix = ".community" if tier == "community" else ""
                include = {"approved", "draft"} if tier == "community" else {"approved"}
                bundle_path = output / f"pack.{locale}{suffix}.zip"
                bundle_rows = []
                with ZipFile(bundle_path, "w") as bundle:
                    for rid, (entries, coverage) in prepared.items():
                        resource = dataset.resources[rid]
                        metadata = {"resource_id": rid, "audio_revision": resource["audio_revision"],
                                    "subtitle_revision": args.revision, "language": locale,
                                    "pack_tier": tier, "schema_version": str(SCHEMA_VERSION)}
                        sqlite_path = output / f"subtitles.{rid}.{locale}{suffix}.sqlite"
                        def visible(lines):
                            return ((cue, text if effective in include else "")
                                    for cue, text, effective in lines)

                        entries_in_order = merge(*(visible(lines) for lines in entries.values()),
                                                 key=lambda entry: ordered_cue(entry[0]))
                        build_sqlite(sqlite_path, metadata, entries_in_order, auxiliary.get(rid), resource)
                        updated = generate(sqlite_path, previous.get((locale, rid, tier)), args.previous_dir,
                                           output, lambda path: release_descriptor(path, args)) if args.updates else {}
                        zip_file(bundle, f"{locale}/{rid}.sqlite", sqlite_path)
                        srt_asset = None
                        if not (args.skip_srt or args.bundle_only):
                            srt_path = output / f"srt.{rid}.{locale}{suffix}.zip"
                            with ZipFile(srt_path, "w") as srt:
                                for unit_id, lines in entries.items():
                                    captions = srt_text((cue, text or cue["source_text"])
                                                        for cue, text in visible(lines))
                                    zip_member(srt, f"{unit_id}.srt", captions.encode("utf-8"))
                            srt_asset = release_descriptor(srt_path, args)
                        sqlite_asset = None
                        if args.bundle_only:
                            sqlite_path.unlink()
                        else:
                            sqlite_asset = release_descriptor(sqlite_path, args)
                        bundle_rows.append({
                            "locale": locale, "native_name": native_name, "resource_id": rid,
                            "audio_revision": resource["audio_revision"], "subtitle_revision": args.revision,
                            "tier": tier, "coverage": coverage, "sqlite": sqlite_asset,
                            "bundle_zip": None, "srt_zip": srt_asset, **updated,
                        })
                    pack = {"schema_version": SCHEMA_VERSION, "locale": locale,
                            "native_name": native_name, "pack_tier": tier, "subtitle_revision": args.revision}
                    zip_member(bundle, f"{locale}/pack.json", json_text(pack).encode("utf-8"))
                descriptor = release_descriptor(bundle_path, args)
                for row in bundle_rows:
                    row["bundle_zip"] = descriptor
                index["packs"].extend(bundle_rows)

        if args.updates:
            # Settings advertises only languages with an approved distribution.
            index["locales"] = {row["locale"]: row["native_name"] for row in index["packs"]
                                if row["tier"] == "approved"}
            missing = previous.keys() - {(row["locale"], row["resource_id"], row["tier"]) for row in index["packs"]}
            if missing:
                raise ValueError(f"release would drop previously published resources: {sorted(missing)}")
            write_json(output / "outdated.json", dataset.outdated)
        write_json(output / "index.json", index)
        manifest = "".join(f"{checksum(path)}  {path.name}\n" for path in sorted(output.iterdir()))
        (output / "SHA256SUMS.txt").write_text(manifest, encoding="utf-8", newline="\n")
        for path in sorted(output.iterdir()):
            path.replace(args.out / path.name)
    return len(index["packs"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    add_root_arg(parser)
    parser.add_argument("--out", type=Path, default=Path("dist"))
    parser.add_argument("--revision", required=True)
    parser.add_argument("--tier", choices=(*TIERS, "both"), default="approved")
    parser.add_argument("--locales", help="comma-separated canonical locale tags; default: locales with locale.json")
    parser.add_argument("--translated-resources-only", action="store_true",
                        help="exclude resources without translations for the selected locale")
    parser.add_argument("--skip-srt", action="store_true", help="build SQLite and bundles without SRT exports")
    parser.add_argument("--bundle-only", action="store_true",
                        help="output only language ZIPs, index.json and SHA256SUMS.txt")
    parser.add_argument("--repo-slug", default=DEFAULT_REPOSITORY)
    parser.add_argument("--release-tag", default="")
    parser.add_argument("--base-url", help="override the download URL prefix")
    parser.add_argument("--aux-dir", type=Path,
                        help="override the revision-matched auxiliary tables in pack-inputs/")
    parser.add_argument("--submissions", choices=("approved", "draft"),
                        help="include uploaded worksheets in the build with this status")
    parser.add_argument("--submission-base", help="Git revision before the change; check new submissions against current source revisions")
    parser.add_argument("--updates", action="store_true", help="emit per-resource baselines and update index")
    parser.add_argument("--previous-dir", type=Path, help="directory containing the last published index and optional assets")
    parser.add_argument("--catalog-base", help="check permanent cue IDs and source revisions against this Git revision")
    args = parser.parse_args(argv)
    if args.previous_dir and not args.updates:
        parser.error("--previous-dir requires --updates")
    try:
        check_string(args.revision, nonempty=True, allow_lf=False)
        dataset = validated(args.root)
        if args.catalog_base:
            check_source_history(dataset, args.catalog_base)
            check_translation_history(dataset, args.catalog_base)
        if args.submissions:
            from submissions import overlay_submissions
            print(f"Validated {overlay_submissions(dataset, args.submissions, args.submission_base)} submitted translation(s).", flush=True)
        needed = dataset.resources.keys() & REQUIRED_AUXILIARY.keys()
        if args.aux_dir is None and needed and (dataset.root / "pack-inputs").is_dir():
            with TemporaryDirectory(prefix="subtitle-pack-inputs-") as auxiliary:
                args.aux_dir = Path(auxiliary)
                for rid in sorted(needed):
                    unpack_auxiliary(dataset.root, rid, args.aux_dir)
                num_packs = build(dataset, args)
        else:
            num_packs = build(dataset, args)
    except (ValueError, OSError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"error: {exc}\n")
    print(f"Built {num_packs} resource/locale/tier pack(s) in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
