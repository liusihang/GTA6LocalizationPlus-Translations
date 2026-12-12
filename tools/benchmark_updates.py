"""Measure producer/consumer on a built subtitle resource, without modifying the release."""
import argparse
from contextlib import closing
import gzip
import json
from pathlib import Path
import resource
import shutil
import sqlite3
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from release_updates import digest, patch_rows, readonly, write_patch


def measure(folder, dest, rid, locale, runtime, sizes):
    sys.path.insert(0, str(runtime))
    from gamesub import subtitle_updates as updater
    index, _ = updater.read_index(str(folder / "index.json"))
    row, = [r for r in index["packs"] if r["resource_id"] == rid and r["locale"] == locale
            and r["tier"] == "approved"]
    bounds = row["baseline"]
    original_revision = row["resource_revision"]
    with TemporaryDirectory(dir=dest, prefix="subtitle-benchmark-") as directory:
        root = Path(directory)
        old_path = root / "original.sqlite"
        with gzip.open(folder / bounds["filename"], "rb") as compressed, old_path.open("wb") as db:
            shutil.copyfileobj(compressed, db, length=1024 * 1024)
        with closing(readonly(old_path)) as old:
            total = old.execute("SELECT count(*) FROM subtitle_cue").fetchone()[0]
            measurements = []
            for size in sizes:
                new_path = root / "changed.sqlite"
                local_path = root / "install" / "languages" / locale / (rid + ".sqlite")
                local_path.parent.mkdir(parents=True, exist_ok=True)
                for path in (new_path, local_path):
                    path.unlink(missing_ok=True)
                    shutil.copyfile(old_path, path)
                with closing(sqlite3.connect(new_path)) as new, new:
                    chosen = new.execute("SELECT cue_id FROM subtitle_cue WHERE rowid % ?=0 AND zh!='' LIMIT ?",
                                         (max(1, total // (size * 3)), size)).fetchall()
                    if len(chosen) != size:
                        raise ValueError(f"not enough translated rows to sample {size} edits")
                    new.executemany("UPDATE subtitle_cue SET zh=zh || '（校订）' WHERE cue_id=?", chosen)
                binding = updater.binding(row)
                patch = root / "benchmark.json.gz"
                start = perf_counter()
                with closing(readonly(new_path)) as current:
                    n, raw = write_patch(patch, binding, (original_revision, original_revision + 1),
                                        patch_rows(old, current))
                patch_time = perf_counter() - start
                assert n == size
                asset = {"filename": patch.name, "url": "", "sha256": digest(patch), "bytes": patch.stat().st_size,
                         "changes": n, "uncompressed_bytes": raw, "from_revision": original_revision,
                         "to_revision": original_revision + 1}
                request = dict(row, patches=[asset], resource_revision=original_revision + 1,
                               baseline=dict(bounds, from_revision=original_revision + 1, to_revision=original_revision + 1))
                start = perf_counter()
                outcome = updater.update_resource(root / "install", request, root)
                update_time = perf_counter() - start
                assert outcome["mode"] == "patch"
                with closing(readonly(local_path)) as actual:
                    actual.execute("ATTACH DATABASE ? AS expected", (
                        (new_path.resolve().as_uri() + "?mode=ro"),))
                    count = actual.execute("""SELECT count(*) FROM subtitle_cue c
                        JOIN expected.subtitle_cue e ON c.rowid=e.rowid
                        WHERE (c.audio_id,c.a,c.b,c.src,c.zh,c.speaker,c.cue_id,c.source_rev)
                           IS NOT (e.audio_id,e.a,e.b,e.src,e.zh,e.speaker,e.cue_id,e.source_rev)""").fetchone()[0]
                    assert count == 0, count
                measurements.append(dict(changes=n, json_bytes=raw, gzip_bytes=asset["bytes"],
                                         generate_seconds=round(patch_time, 6), update_seconds=round(update_time, 6)))
    maxrss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)
    return dict(resource=rid, locale=locale, cue_count=total, database_bytes=bounds["uncompressed_bytes"],
                resource_gzip_bytes=bounds["bytes"], language_zip_bytes=row["bundle_zip"]["bytes"],
                peak_rss_bytes=maxrss, measurements=measurements)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-dir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True, help="scripts/gamesub/python in the runtime checkout")
    parser.add_argument("--work-dir", type=Path, required=True, help="scratch directory; use a local SSD")
    parser.add_argument("--resource", default="police_unified")
    parser.add_argument("--locale", default="zh-Hans")
    parser.add_argument("--sizes", type=int, nargs="+", default=[1, 100, 10_000])
    args = parser.parse_args()
    args.report.write_text(json.dumps(measure(args.release_dir, args.work_dir, args.resource, args.locale,
                                              args.runtime, args.sizes), indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
