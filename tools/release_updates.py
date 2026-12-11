"""Generate streaming subtitle deltas from verified, previously released SQLite baselines."""
from contextlib import closing
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
from urllib.parse import urlparse
from urllib.request import urlopen

from _common import read_json, under

UPDATE_FORMAT = 1
DB_FORMAT = "1"
RETAIN_PATCHES = 8
META_BINDING = ("resource_id", "audio_revision", "language", "pack_tier",
                "subtitle_db_format", "structure_sha256")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def metadata(db):
    return dict(db.execute("SELECT key,value FROM meta"))


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def hash_row(hasher, row):
    hasher.update((json.dumps(row, ensure_ascii=False, separators=(",", ":"),
                              default=lambda b: {"hex": b.hex()}) + "\n").encode("utf-8"))


def patch_rows(before, current):
    """The structure hash binds row order; check stable IDs again while streaming."""
    query = "SELECT cue_id,source_rev,zh FROM subtitle_cue ORDER BY rowid"
    for old, new in zip(before.execute(query), current.execute(query), strict=True):
        if old[:2] != new[:2]:
            raise ValueError("equal structure hashes but different subtitle identity")
        if old[2] != new[2]:
            row = dict(op="set_translation" if new[2] else "clear_translation",
                       cue_id=new[0], source_rev=new[1])
            if new[2]:
                row["text"] = new[2]
            yield row


def write_patch(output, binding, revisions, rows):
    """Write one gzip stream; keep memory independent of the number of changed cues."""
    start, end = revisions
    header = dict(binding, patch_format=UPDATE_FORMAT, from_revision=start, to_revision=end)
    count = raw = 0
    with output.open("wb") as target, gzip.GzipFile(filename="", fileobj=target, mode="wb", mtime=0) as stream:
        def write(data):
            nonlocal raw
            data = data.encode("utf-8")
            raw += len(data)
            stream.write(data)
        write(json.dumps(header, ensure_ascii=False, separators=(",", ":"))[:-1] + ',"changes":[')
        for row in rows:
            if count:
                write(",")
            write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            count += 1
        write("]}\n")
    return count, raw


def compress_database(path, output):
    with path.open("rb") as source, output.open("wb") as target:
        with gzip.GzipFile(filename="", fileobj=target, mode="wb", compresslevel=6, mtime=0) as stream:
            shutil.copyfileobj(source, stream, length=1024 * 1024)


def previous_rows(directory):
    if directory is None:
        return {}
    index = read_json(directory / "index.json")
    if "update_format" not in index:
        return {}  # Schema 1 language ZIPs cannot provide a trustworthy patch baseline.
    if index["update_format"] != UPDATE_FORMAT:
        raise ValueError("previous release uses an unsupported update format")
    rows = {}
    for row in index["packs"]:
        key = row["locale"], row["resource_id"], row["tier"]
        if key in rows:
            raise ValueError(f"duplicate previous index key: {key}")
        rows[key] = row
    return rows


def previous_database(directory, descriptor, target):
    filename = descriptor["filename"]
    path = under(directory, filename)
    if not path.is_file():
        url = descriptor["url"]
        if urlparse(url).scheme != "https":
            raise ValueError(f"missing previous asset {filename}")
        with urlopen(url, timeout=60) as response, path.open("xb") as stream:
            shutil.copyfileobj(response, stream, length=1024 * 1024)
    if path.stat().st_size != descriptor["bytes"] or digest(path) != descriptor["sha256"]:
        raise ValueError(f"previous asset failed verification: {filename}")
    with gzip.open(path, "rb") as source, target.open("wb") as output:
        shutil.copyfileobj(source, output, length=1024 * 1024)


def generate(db_path, previous, previous_dir, output, describe):
    with closing(sqlite3.connect(db_path)) as current:
        meta = metadata(current)
        binding = {key: meta[key] for key in META_BINDING}
        # Wire names follow the language pack index.
        binding["locale"] = binding.pop("language")
        binding.pop("subtitle_db_format")
        revision = 1
        patches = []
        stem = db_path.name.removesuffix(".sqlite")
        if previous:
            last = previous["resource_revision"]
            revision = last + 1
            if (previous["audio_revision"], previous["structure_sha256"]) == (
                    binding["audio_revision"], binding["structure_sha256"]):
                patch_path = output / f"{stem}.{last}-{revision}.json.gz"
                with TemporaryDirectory(dir=output) as work:
                    old_path = Path(work) / "previous.sqlite"
                    previous_database(previous_dir, previous["baseline"], old_path)
                    with closing(readonly(old_path)) as before:
                        old_meta = metadata(before)
                        if (any(old_meta[key] != meta[key] for key in META_BINDING)
                                or old_meta["resource_revision"] != str(last)):
                            raise ValueError("previous release baseline disagrees with index")
                        count, raw = write_patch(patch_path, binding, (last, revision),
                                                 patch_rows(before, current))
                # Retain only the suffix usable by the next release. Local test builds
                # copy previous assets with no published URL into the new directory.
                for descriptor in previous["patches"][-(RETAIN_PATCHES - bool(count)):]:
                    if not descriptor["url"]:
                        source = under(previous_dir, descriptor["filename"])
                        if source.stat().st_size != descriptor["bytes"] or digest(source) != descriptor["sha256"]:
                            raise ValueError("previous local patch failed verification")
                        shutil.copyfile(source, output / descriptor["filename"])
                    patches.append(descriptor)
                if count:
                    patches.append(dict(describe(patch_path), from_revision=last, to_revision=revision,
                                        changes=count, uncompressed_bytes=raw))
                else:
                    patch_path.unlink()
                    revision = last
        current.execute("INSERT INTO meta VALUES ('resource_revision',?)", (str(revision),))
        current.commit()
    baseline_path = output / f"{stem}.{revision}.sqlite.gz"
    compress_database(db_path, baseline_path)
    return dict(resource_revision=revision, structure_sha256=binding["structure_sha256"],
                baseline=dict(describe(baseline_path), from_revision=revision, to_revision=revision,
                              uncompressed_bytes=db_path.stat().st_size), patches=patches)
