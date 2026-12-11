"""Verify the Schema v1 index and checksums in a pack output directory."""

import argparse
import gzip
from urllib.parse import urlsplit
from datetime import datetime
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

from _common import STATES, TIERS, check_string, decode_json, read_json, read_utf8, safe_segment, under
from build_pack import checksum
from validate import fields, require_canonical, versioned


def verify(directory):
    manifest = {}
    for line in read_utf8(directory / "SHA256SUMS.txt").splitlines():
        digest, _, filename = line.partition("  ")
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or filename in manifest:
            raise ValueError(f"invalid checksum entry: {line!r}")
        path = under(directory, filename)
        if digest != checksum(path):
            raise ValueError(f"SHA-256 mismatch: {filename}")
        manifest[filename] = digest
    if "index.json" not in manifest:
        raise ValueError("missing checksum for index.json")
    expected = {"index.json"}
    index = read_json(directory / "index.json")
    schema = {"generated_at": str, "repository": str, "release_tag": str, "packs": list}
    updating = "update_format" in index
    if updating:
        schema.update(update_format=int, minimum_player_api=int, locale_fallbacks=dict)
        if index["update_format"] != 1 or index["minimum_player_api"] != 1:
            raise ValueError("unknown update protocol")
        if "outdated.json" not in manifest or not isinstance(read_json(directory / "outdated.json"), list):
            raise ValueError("missing outdated translation report")
        expected.add("outdated.json")
    if updating and "locales" in index:
        schema["locales"] = dict
    versioned(index, schema)
    datetime.strptime(index["generated_at"], "%Y-%m-%dT%H:%M:%SZ")
    check_string(index["repository"], nonempty=True, allow_lf=False)
    if not index["packs"]:
        raise ValueError("index must contain at least one pack")
    keys = set()
    bundles = {}
    published = {}
    coverage_keys = dict.fromkeys((*STATES, "total"), int)
    for item in index["packs"]:
        fields(item, {"locale": str, "native_name": str, "resource_id": str, "audio_revision": str,
                      "subtitle_revision": str, "tier": str, "coverage": dict, "sqlite": (dict, type(None)),
                      "bundle_zip": dict, "srt_zip": (dict, type(None))},
               {"resource_revision": int, "structure_sha256": str, "baseline": dict, "patches": list}
               if updating else {})
        locale = require_canonical(item["locale"])
        resource, tier = safe_segment(item["resource_id"]), item["tier"]
        key = (resource, locale, tier)
        if tier not in TIERS or key in keys:
            raise ValueError(f"invalid or duplicate pack key: {key}")
        keys.add(key)
        if tier == "approved":
            native_name = item["native_name"]
            check_string(native_name, nonempty=True, allow_lf=False)
            if published.setdefault(locale, native_name) != native_name:
                raise ValueError(f"inconsistent language name for {locale}")
        coverage = fields(item["coverage"], coverage_keys)
        if min(coverage.values()) < 0 or coverage["total"] != sum(coverage[name] for name in STATES):
            raise ValueError(f"invalid coverage for {key}")
        suffix = ".community" if tier == "community" else ""
        filenames = {"sqlite": f"subtitles.{resource}.{locale}{suffix}.sqlite",
                     "bundle_zip": f"pack.{locale}{suffix}.zip",
                     "srt_zip": f"srt.{resource}.{locale}{suffix}.zip"}
        for name, filename in filenames.items():
            if item[name] is None:
                continue
            asset = fields(item[name], {"filename": str, "url": str, "sha256": str, "bytes": int})
            if asset["filename"] != filename:
                raise ValueError(f"wrong filename for {key}: {asset['filename']!r}, expected {filename!r}")
            path = under(directory, filename)
            if asset["sha256"] != manifest.get(filename) or asset["bytes"] != path.stat().st_size:
                raise ValueError(f"index SHA-256 or size mismatch: {filename}")
            expected.add(filename)
        if updating:
            verify_updates(directory, item, manifest, expected)
        bundles.setdefault(filenames["bundle_zip"], {f"{locale}/pack.json"}).add(f"{locale}/{resource}.sqlite")
    if "locales" in index and index["locales"] != published:
        raise ValueError("published languages do not match the approved subtitle packs")
    for filename, members in bundles.items():
        with ZipFile(under(directory, filename)) as bundle:
            if sorted(bundle.namelist()) != sorted(members):
                raise ValueError(f"ZIP files do not match the resource index: {filename}")
    on_disk = {path.name for path in directory.iterdir() if path.suffix in (".zip", ".sqlite", ".gz") or path.name == "outdated.json"}
    if manifest.keys() != expected or on_disk != expected - {"index.json"}:
        raise ValueError("SHA256SUMS.txt, index.json and the files on disk cover different assets")
    return len(expected)


def verify_updates(directory, item, manifest, expected):
    revision = item["resource_revision"]
    digest = item["structure_sha256"]
    if revision < 1 or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("invalid resource revision or structure digest")
    assets = [item["baseline"], *item["patches"]]
    prior = None
    for number, entry in enumerate(assets):
        required = {"filename": str, "url": str, "sha256": str, "bytes": int,
                    "from_revision": int, "to_revision": int, "uncompressed_bytes": int}
        if number:
            required["changes"] = int
        fields(entry, required)
        path = under(directory, entry["filename"])
        start, end = entry["from_revision"], entry["to_revision"]
        if not re.fullmatch(r"[0-9a-f]{64}", entry["sha256"]) or (
                min(entry["bytes"], entry["uncompressed_bytes"], start) < 1):
            raise ValueError("invalid update asset digest, size or revision")
        if not number:
            if start != revision or end != revision or not path.name.endswith(".sqlite.gz"):
                raise ValueError("baseline does not match its resource revision")
        elif (not start < end <= revision or entry["changes"] < 1 or
              (prior is not None and start != prior) or not path.name.endswith(".json.gz")):
            raise ValueError("invalid patch chain")
        if number:
            prior = end
        if number and not path.is_file():
            url = urlsplit(entry["url"])
            if (url.scheme != "https" or not url.hostname or
                    (item["baseline"]["url"] and entry["url"].rsplit("/", 1)[0] ==
                     item["baseline"]["url"].rsplit("/", 1)[0])):
                raise ValueError(f"missing published patch: {path.name}")
            continue
        if manifest.get(path.name) != entry["sha256"] or path.stat().st_size != entry["bytes"]:
            raise ValueError(f"update asset SHA-256 or size mismatch: {path.name}")
        expected.add(path.name)
        if number:
            with gzip.open(path, "rt", encoding="utf-8") as stream:
                patch = decode_json(stream.read())
            binding = {name: item[name] for name in ("locale", "resource_id", "audio_revision", "structure_sha256")}
            binding.update(patch_format=1, pack_tier=item["tier"], from_revision=start, to_revision=end)
            if any(patch.get(key) != value for key, value in binding.items()) or len(patch["changes"]) != entry["changes"]:
                raise ValueError("patch header does not match its index")
    if prior is not None and prior != revision:
        raise ValueError("patch chain does not reach current revision")

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    try:
        verified = verify(args.directory)
    except (ValueError, OSError, BadZipFile) as exc:
        parser.exit(1, f"error: {exc}\n")
    print(f"Verified index.json and SHA-256 for {verified} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
