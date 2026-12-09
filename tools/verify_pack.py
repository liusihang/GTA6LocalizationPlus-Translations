"""Verify the Schema v1 index and checksums in a pack output directory."""

import argparse
from datetime import datetime
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

from _common import STATES, TIERS, check_string, read_json, read_utf8, safe_segment, under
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
    index = versioned(read_json(directory / "index.json"), {
        "generated_at": str, "repository": str, "release_tag": str, "packs": list,
    })
    datetime.strptime(index["generated_at"], "%Y-%m-%dT%H:%M:%SZ")
    check_string(index["repository"], nonempty=True, allow_lf=False)
    if not index["packs"]:
        raise ValueError("index must contain at least one pack")
    keys = set()
    bundles = {}
    coverage_keys = dict.fromkeys((*STATES, "total"), int)
    for item in index["packs"]:
        fields(item, {"locale": str, "native_name": str, "resource_id": str, "audio_revision": str,
                      "subtitle_revision": str, "tier": str, "coverage": dict, "sqlite": (dict, type(None)),
                      "bundle_zip": dict, "srt_zip": (dict, type(None))})
        locale = require_canonical(item["locale"])
        resource, tier = safe_segment(item["resource_id"]), item["tier"]
        key = (resource, locale, tier)
        if tier not in TIERS or key in keys:
            raise ValueError(f"invalid or duplicate pack key: {key}")
        keys.add(key)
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
        bundles.setdefault(filenames["bundle_zip"], {f"{locale}/pack.json"}).add(f"{locale}/{resource}.sqlite")
    for filename, members in bundles.items():
        with ZipFile(under(directory, filename)) as bundle:
            if sorted(bundle.namelist()) != sorted(members):
                raise ValueError(f"ZIP files do not match the resource index: {filename}")
    on_disk = {path.name for path in directory.iterdir() if path.suffix in (".zip", ".sqlite")}
    if manifest.keys() != expected or on_disk != expected - {"index.json"}:
        raise ValueError("SHA256SUMS.txt, index.json and the files on disk cover different assets")
    return len(expected)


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
