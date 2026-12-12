"""Export translator-facing TSV archives, one sheet per catalog unit."""

import argparse
import csv
import io
from itertools import islice
from pathlib import Path
from tempfile import TemporaryDirectory

from _common import add_root_arg, decode_json, read_json, read_jsonl, safe_segment, srt_stamp, unit_parts
from build_pack import checksum, zip_member
from validate import unit_schema
from zipfile import ZipFile


COLUMNS = ("source_text", "reference_zh_hans", "translation", "track", "audio_id", "timing",
           "speaker", "context", "cue_id", "source_rev", "entry_mode", "unit_id")
INDEX_COLUMNS = ("sheet", "unit_id", "title", "subtitle_rows", "audio_tracks")
PREVIEW_ROWS = 25
INSTRUCTIONS = """# How to translate / 怎么翻译

1. Open `INDEX.tsv` to choose a unit, then open its TSV in Excel or LibreOffice.
   If asked, select UTF-8 and Tab as the delimiter.
2. Read `source_text`. `reference_zh_hans` is the existing Simplified Chinese reference.
   Fill in `translation` only. Leave any line you're skipping blank.
3. Save as UTF-8 TSV (tab-separated text). Upload the same file under `submissions/<locale>/`
   in a pull request. Keep the filename, `unit_id`, `cue_id`, and `source_rev`.
   You may keep one category folder from the ZIP. Omit `INDEX.tsv` and submit each cue only once.
   GitHub checks the upload and rebuilds the databases automatically.

1. 打开 `INDEX.tsv` 选一个单元，再用 Excel 或 LibreOffice 打开对应 TSV。
   如果软件询问格式，选择 UTF-8 编码和制表符分隔。
2. 看 `source_text`（原文）和可选的 `reference_zh_hans`（简中参考），只填写 `translation`（你的译文）。
   不翻的句子留空。每条时间轴对应 `audio_id` 指定的单独音轨。
3. 保存为 UTF-8 TSV，把同名原文件上传到 `submissions/<语种>/` 并发起 Pull Request。
   保留 `unit_id`、`cue_id`、`source_rev`。可保留一层分类目录。无须上传 `INDEX.tsv`，同一语种的每条字幕只提交一次。
   GitHub 会自动校验并重建数据库。
"""


def text_cell(value):
    # Source data is read-only in the sheet. Keep spreadsheet apps from treating it as a formula.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def tsv(header, rows):
    output = io.StringIO(newline="")
    writer = csv.writer(output, dialect="excel-tab", lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def sheet_rows(cues, tracks, references, unit_id):
    for cue in cues:
        audio_id = cue["audio_id"]
        cue_id = cue["cue_id"]
        reference = references.get(cue_id)
        text = reference["text"] if reference and reference["source_rev"] == cue["source_rev"] else ""
        yield (text_cell(cue["source_text"]), text_cell(text), "",
               text_cell(tracks[audio_id]), text_cell(audio_id),
               f"{srt_stamp(cue['start_ms'])} --> {srt_stamp(cue['end_ms'])}",
               text_cell(cue["speaker"]), text_cell(cue["context"]), cue_id, cue["source_rev"], "translate", unit_id)


def jsonl(path):
    for _, line in read_jsonl(path):
        yield decode_json(line)


def track_titles(resource):
    metadata = read_json(resource / "resource.json")
    tracks = {audio_id: row["title"] for audio_id, row in metadata["tracks"].items()}
    for name in metadata.get("track_shards", []):
        shard = read_json(resource / "tracks" / safe_segment(name))
        tracks.update((audio_id, row["title"]) for audio_id, row in shard.items())
    return tracks


def export(root, out, resource_id=None, group=None):
    catalog = root / "catalog"
    resources = sorted(path for path in catalog.iterdir() if path.is_dir() and not path.name.startswith(".")
                       and (resource_id is None or path.name == resource_id))
    out = out.resolve()
    if out.exists():
        raise ValueError(f"output directory already exists: {out}")
    with TemporaryDirectory(prefix=".translation-kits-", dir=out.parent) as temp:
        staging = Path(temp) / "kits"
        staging.mkdir()
        report = ["| Resource | Worksheets | Subtitle rows | Download |", "| --- | ---: | ---: | --- |"]
        for resource in resources:
            rid = resource.name
            unit_files = sorted((resource / group).glob("*/unit.json") if group
                                else resource.glob("*/*/unit.json"))
            if not unit_files:
                continue
            tracks = track_titles(resource)
            suffix = f".{group}" if group else ""
            archive_name = f"translation-kit.{rid}{suffix}.zip"
            with ZipFile(staging / archive_name, "w") as archive:
                zip_member(archive, "README.md", INSTRUCTIONS.encode("utf-8"))
                index = []
                preview = None
                for unit_file in unit_files:
                    unit_id = unit_file.parent.relative_to(catalog).as_posix()
                    _, group, name = unit_parts(unit_id)
                    path = f"{group}/{name}.tsv"
                    title = unit_schema(read_json(unit_file), unit_id)["title"]
                    cues = list(jsonl(unit_file.with_name("cues.jsonl")))
                    translation_file = root / "l10n" / "zh-Hans" / (unit_id + ".jsonl")
                    try:
                        refs = {row["cue_id"]: row for row in jsonl(translation_file)}
                    except FileNotFoundError:
                        refs = {}
                    count = len(cues)
                    track_count = len({cue["audio_id"] for cue in cues})
                    index.append((path, unit_id, text_cell(title), count, track_count))
                    zip_member(archive, path, tsv(COLUMNS, sheet_rows(cues, tracks, refs, unit_id)))
                    if count and (preview is None or count >= PREVIEW_ROWS > preview[0]):
                        preview = (count, unit_id, path, tsv(COLUMNS, sheet_rows(
                            islice(cues, PREVIEW_ROWS), tracks, refs, unit_id)))
                zip_member(archive, "INDEX.tsv", tsv(INDEX_COLUMNS, index))
            total = sum(row[3] for row in index)
            report.append(f"| {rid} | {len(index):,} | {total:,} | [{archive_name}]({archive_name}) |")
            if preview:
                _, unit_id, path, content = preview
                preview_folder = staging / "preview" / rid / Path(path).parent
                preview_folder.mkdir(parents=True)
                (preview_folder / Path(path).name).write_bytes(content)
                print(f"{rid}: {len(index):,} worksheets, {total:,} rows, preview {unit_id}", flush=True)
        if len(report) == 2:
            raise ValueError("no catalog units to export")
        (staging / "README.md").write_text(INSTRUCTIONS + "\n" + "\n".join(report) + "\n", encoding="utf-8")
        files = sorted(p for p in staging.rglob("*") if p.is_file())
        (staging / "SHA256SUMS.txt").write_text("".join(
            f"{checksum(p)}  {p.relative_to(staging).as_posix()}\n" for p in files), encoding="utf-8")
        staging.rename(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    add_root_arg(parser)
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    parser.add_argument("--resource", help="only export the selected resource")
    parser.add_argument("--group", type=safe_segment, help="only export the selected catalog group")
    args = parser.parse_args(argv)
    try:
        export(args.root, args.out, args.resource, args.group)
    except (ValueError, OSError, csv.Error, KeyError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
