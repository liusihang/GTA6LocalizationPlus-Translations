"""Export context-first translation sheets without changing catalog cue IDs."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, field
import hashlib
from itertools import groupby
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from _common import add_root_arg, read_json, srt_stamp, safe_segment, unpack_auxiliary, write_json
from build_pack import checksum, zip_member
from export_translation_kits import jsonl, text_cell, tsv


COLUMNS = ("source_text", "reference_zh_hans", "translation", "entry_mode", "group_id", "group_title",
           "part", "role", "track", "audio_id", "clip_timing", "group_timing", "context",
           "unit_id", "cue_id", "source_rev")
INDEX = ("sheet", "category", "group_id", "title", "editable_rows", "context_rows", "audio_tracks", "notes")
NPC_CATEGORIES = {"短句往返": "short-exchanges", "未配对及场景发言素材": "unpaired-scene-lines",
                  "单方长篇": "monologues", "双向及群体场景分段": "scene-dialogues",
                  "遛狗": "dog-walking", "街头成对步行": "street-pairs"}
GUIDE = """# Grouped translation sheets / 按语境分组的翻译表

Open `INDEX.tsv` to pick a group. Open its TSV in Excel or LibreOffice (UTF-8, Tab).
Fill `translation` only on rows marked `translate`; rows marked `context-only` are for reading.
Upload the same TSV under `submissions/<locale>/` in a pull request. Keep `unit_id`, `cue_id`, and `source_rev` unchanged.
You may keep one category folder from the ZIP. Omit `INDEX.tsv` and submit each cue only once.
GitHub checks the upload and rebuilds the databases automatically.
`clip_timing` is local to its audio track. `group_timing`, where present, follows the existing group or assembled episode.

打开 `INDEX.tsv` 选一组，用 Excel 或 LibreOffice 打开对应 TSV（UTF-8、制表符分隔）。
只为 `entry_mode` 为 `translate` 的行填写 `translation`；`context-only` 行仅供阅读。
把同名 TSV 上传到 `submissions/<语种>/` 并发起 Pull Request，保留 `unit_id`、`cue_id` 和 `source_rev`。
可保留一层分类目录。无须上传 `INDEX.tsv`，同一语种的每条字幕只提交一次。
GitHub 会自动校验并重建数据库。
`clip_timing` 是单条音轨内的时间，`group_timing` 是组内或拼接整集的时间。
"""


@dataclass
class Sheet:
    category: str
    key: str
    title: str
    note: str = ""
    rows: list = field(default_factory=list)

    @property
    def path(self):
        return f"{self.category}/{safe_segment(self.key)}.tsv"


def stable_key(text):
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:72].strip("-")
    return f"{slug or 'group'}-{hashlib.sha256(text.encode()).hexdigest()[:10]}"


def window(start, end):
    return f"{srt_stamp(start)} --> {srt_stamp(end)}"


def combine(*values):
    return " | ".join(dict.fromkeys(v for v in values if v))


def npc_arrangement(text):
    descriptions = (
        ("同应答语境", "按应答语境归组，优先搭配不同声线"),
        ("同声线、同事件", "按声线和事件归组，保留原始发言和备选版本"),
        ("同话题、同角色", "按话题和角色分段，优先采用同一录音版本和不同声线；角色可共用声线库"),
        ("沿用原 943 组", "沿用原 943 组的声线、系列、场景和片段顺序"),
        ("单独录音", "独立录音，保留各段的声线和录音版本"),
        ("intro, chat1/part1", "intro, chat1/part1, chat2/part2, chat3/part3, outro, button; same-phase a/b/c clips are alternatives"),
        ("同声线、同 take", "按同一声线、同一录音版本和原片段编号排列"),
        ("intro, chat1_a", "intro, chat1_a, chat1_b, chat2_a, chat2_b, chat2_c, chat3_a, chat3_b, outro_a, outro_b, button; a/b/c are transcript subparts"),
    )
    if any(text == label for _, label in descriptions):
        return text
    return next((label for prefix, label in descriptions if text.startswith(prefix)), "")


def sheet_row(sheet, audio_id, track, record=None, *, editable=True, part="", role="", timing="", note="", ref=""):
    unit_id, cue, reference = record if record else ("", {}, "")
    if record:
        local_timing = window(cue["start_ms"], cue["end_ms"])
        reference = (ref or reference) if cue["source_rev"] == 1 else reference
    else:
        local_timing, reference = "", ref
    return (text_cell(cue.get("source_text", "")), text_cell(reference), "",
            "translate" if record and editable else "context-only", sheet.key, text_cell(sheet.title),
            part, text_cell(role or cue.get("speaker", "")), text_cell(track), text_cell(audio_id),
            local_timing, timing, text_cell(combine(cue.get("context", ""), note)),
            unit_id, cue.get("cue_id", ""), cue.get("source_rev", ""))


def read_catalog(root, resource):
    units = root / "catalog" / resource
    version = read_json(units / "resource.json")["audio_revision"]
    tracks = defaultdict(list)
    for file in sorted(units.glob("*/*/cues.jsonl")):
        unit_id = file.parent.relative_to(root / "catalog").as_posix()
        target = root / "l10n" / "zh-Hans" / (unit_id + ".jsonl")
        try:
            refs = {row["cue_id"]: row for row in jsonl(target)}
        except FileNotFoundError:
            refs = {}
        for cue in jsonl(file):
            row = refs.get(cue["cue_id"])
            text = row["text"] if row and row["source_rev"] == cue["source_rev"] else ""
            tracks[cue["audio_id"]].append((unit_id, cue, text))
    for rows in tracks.values():
        rows.sort(key=lambda row: (row[1]["start_ms"], row[1]["end_ms"], row[1]["cue_id"]))
    if not tracks:
        raise ValueError(f"no canonical subtitles for {resource}")
    return version, tracks


def track_context(root, resource, version):
    data = read_json(root / "worksheet-inputs" / f"{resource}.json")
    if (data["resource_id"], data["audio_revision"]) != (resource, version):
        raise ValueError(f"{resource} track metadata has the wrong audio_revision")
    return data["tracks"]


def music_sheets(cues, tracks):
    for aid, records in sorted(cues.items(), key=lambda pair: tracks[pair[0]][0].casefold()):
        title, metadata = tracks[aid]
        instrumental = all("instrumental" in cue.get("flags", []) for _, cue, _ in records)
        category = "instrumental" if instrumental else "songs"
        note = combine(f"Artist / 歌手: {metadata['artist']}" if metadata.get("artist") else "",
                       "Instrumental notice / 纯音乐提示" if instrumental else "Entire song / 整首歌",
                       "Track metadata says instrumental, but the catalog has text / 音轨标注纯音乐，字幕库仍有原文"
                       if metadata.get("instrumental") and not instrumental else "")
        sheet = Sheet(category, f"{stable_key(title)}-{safe_segment(aid)}", title, note)
        for row in records:
            sheet.rows.append(sheet_row(sheet, aid, title, row))
        yield sheet


def radio_bucket(aid, title, data, layout):
    refs = data.get("refs", [])
    if aid in layout:
        show, part, offset = layout[aid]
        note = "Existing assembled episode / 按已有整集拼接顺序"
        if show in ("El Otro Lado_第1集", "El Otro Lado_第2集"):
            note += "；第 1、2 集对应 A、B 组"
        return "talk-episodes", show, note, (offset, aid), part, offset
    categories = {r.get("category") for r in refs}
    if "podcast" in categories:
        return "podcast-episodes", title, "One complete episode / 单集完整音轨", (0, aid), "1", 0
    if "mixed_radio" in categories:
        return "long-mixes", title, "One continuous mix / 单条连续混音", (0, aid), "1", 0
    names = sorted({r["station"] for r in refs if r.get("station")}, key=str.casefold)
    kinds = sorted({r["kind"] for r in refs if r.get("kind")})
    programs = sorted({r["program"] for r in refs if r.get("program")})
    station = names[0] if len(names) == 1 else "Shared stations" if names else "Unknown station"
    kind = next((k for k in ("snapmatic", "news", "advert", "talk", "show", "banter", "ident", "speech") if k in categories), "other")
    if kind in ("snapmatic", "news", "advert"):
        group_title = {"snapmatic": "Snapmatic", "news": "News", "advert": "Advertising"}[kind]
    else:
        group_title = f"{station} · {kind}"
        if kind in ("talk", "show") and len(programs) == 1:
            group_title += f" · {programs[0]}"
    note = combine("Stations / 电台: " + ", ".join(names) if names else "",
                   "Programs / 节目: " + ", ".join(programs) if programs else "",
                   "Clip roles / 片段用途: " + ", ".join(kinds) if kinds else "")
    return kind, group_title, note, (title.casefold(), aid), "", None


def radio_sheets(cues, tracks, layout):
    groups = defaultdict(list)
    for aid in cues:
        title, data = tracks[aid]
        cat, label, note, order, part, offset = radio_bucket(aid, title, data, layout)
        groups[cat, label].append((order, aid, title, note, part, offset))
    for (cat, label), items in sorted(groups.items()):
        ordered = sorted(items)
        note = ordered[0][3] if cat in {"talk-episodes", "podcast-episodes", "long-mixes"} else "Clips by station and category / 按电台和栏目整理片段"
        sheet = Sheet(cat, stable_key(label), label, note)
        for _, aid, track, clip_note, part, offset in ordered:
            for record in cues[aid]:
                cue = record[1]
                timing = "" if offset is None else window(offset + cue["start_ms"], offset + cue["end_ms"])
                sheet.rows.append(sheet_row(sheet, aid, track, record, part=part, timing=timing,
                                            note=clip_note if offset is None or not sheet.rows else ""))
        yield sheet


NPC_QUERY = """
SELECT g.id,g.category,g.title,g.arrangement,p.position,t.id,t.title,p.role,p.voice,p.part,p.take,
       c.cue_number,c.role,c.a,c.b,c.zh,c.note,o.group_id,o.position
FROM npc_group g
JOIN npc_group_clip p ON p.group_id=g.id
JOIN worksheet_tracks t ON t.n=p.n
LEFT JOIN npc_group_cue c ON c.group_id=g.id AND c.position=p.position AND c.n=p.n
LEFT JOIN npc_cue_origin o ON o.n=c.n AND o.cue_number=c.cue_number
ORDER BY g.category,g.id,p.position,c.a,c.b,c.cue_number
"""


def npc_sheets(cues, track_metadata, auxiliary, version):
    records = {row[1]["cue_id"]: row for entries in cues.values() for row in entries}
    with closing(sqlite3.connect(auxiliary.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        meta = dict(db.execute("SELECT key,value FROM meta"))
        if (meta.get("resource_id"), meta.get("audio_revision")) != ("npc", version):
            raise ValueError("NPC group, track, and caption revisions differ")
        db.execute("CREATE TEMP TABLE worksheet_tracks(n INTEGER PRIMARY KEY, id TEXT, title TEXT)")
        db.executemany("INSERT INTO worksheet_tracks VALUES(?,?,?)", ((int(n), *row) for n, row in track_metadata.items()))
        expected_groups = db.execute("SELECT COUNT(*) FROM npc_group").fetchone()[0]
        expected_occurrences = db.execute("SELECT COUNT(*) FROM npc_group_cue").fetchone()[0]
        count = occurrences = 0
        for (gid, category, title, arrangement), entries in groupby(db.execute(NPC_QUERY), lambda r: r[:4]):
            arrangement = npc_arrangement(arrangement or "")
            sheet = Sheet(NPC_CATEGORIES.get(category, stable_key(category)), gid,
                          title or gid, combine(category, arrangement))
            count += 1
            for _, _, _, _, position, aid, track, clip_role, voice, part, take, number, role, a, b, zh, note, origin, origin_pos in entries:
                record = records.get(f"npc_{aid}_c{number:06d}") if number is not None else None
                occurrences += number is not None
                status = ("No transcript for this clip / 此音轨无字幕" if number is None else
                          "No canonical source cue / 无可回写的源句" if record is None else "")
                context = combine(arrangement if not sheet.rows else "", status, f"Voice / 声线: {voice}" if voice else "",
                                  f"Part / 原片段: {part}" if part is not None else "",
                                  f"Take / 版本: {take}" if take is not None else "", note)
                timing = window(round(a * 1000), round(b * 1000)) if a is not None and b is not None else ""
                sheet.rows.append(sheet_row(sheet, aid, track, record, editable=(origin, origin_pos) == (gid, position),
                                            part=position, role=role or clip_role, timing=timing, note=context, ref=zh or ""))
            yield sheet
        if (count, occurrences) != (expected_groups, expected_occurrences):
            raise ValueError(f"NPC source groups or cue occurrences omitted: {(count, occurrences)}")


def output_kit(out, resource, sheets, canonical):
    expected = {row[1]["cue_id"] for rows in canonical.values() for row in rows}
    archive_name = f"translation-kit.{resource}.zip"
    seen, index, paths = set(), [], set()
    sample = None
    counts = Counter()
    with ZipFile(out / archive_name, "w") as zip_file:
        zip_member(zip_file, "README.md", GUIDE.encode("utf-8"))
        for sheet in sheets:
            if sheet.path in paths:
                raise ValueError(f"duplicate sheet path: {sheet.path}")
            paths.add(sheet.path)
            ids = [row[-2] for row in sheet.rows if row[3] == "translate"]
            if len(ids) != len(set(ids)) or seen.intersection(ids):
                raise ValueError(f"duplicate editable cue in {sheet.path}")
            seen.update(ids)
            n, other = len(ids), len(sheet.rows) - len(ids)
            tracks = len({row[9] for row in sheet.rows})
            index.append((sheet.path, sheet.category, sheet.key, text_cell(sheet.title), n, other, tracks, text_cell(sheet.note)))
            content = tsv(COLUMNS, sheet.rows)
            zip_member(zip_file, sheet.path, content)
            counts[sheet.category] += 1
            good = (resource == "npc" and sheet.category == "scene-dialogues" and tracks >= 2 and n) or (
                resource == "radio" and sheet.category == "talk-episodes" and tracks >= 2) or (
                resource == "music" and sheet.category == "songs" and n >= 10)
            if good and (sample is None or sample[0] is False):
                sample = (True, sheet.path, content)
            elif sample is None:
                sample = (False, sheet.path, content)
        if seen != expected:
            raise ValueError(f"{resource}: {len(expected-seen)} missing and {len(seen-expected)} extra editable cues")
        zip_member(zip_file, "INDEX.tsv", tsv(INDEX, index))
    (out / f"index.{resource}.tsv").write_bytes(tsv(INDEX, index))
    if sample:
        preview = out / "preview" / resource / sample[1]
        preview.parent.mkdir(parents=True)
        preview.write_bytes(sample[2])
    return {"worksheets": len(index), "editable_rows": len(seen), "context_rows": sum(row[5] for row in index),
            "categories": dict(sorted(counts.items())), "preview": sample[1] if sample else ""}


def export(root, out):
    out = out.resolve()
    if out.exists():
        raise ValueError(f"output directory already exists: {out}")
    with TemporaryDirectory(prefix=".grouped-kits-", dir=out.parent) as temp:
        staging = Path(temp) / "kits"
        staging.mkdir()
        report = {}
        npc_aux = unpack_auxiliary(root, "npc", Path(temp))
        for resource in ("npc", "music", "radio"):
            version, cues = read_catalog(root, resource)
            tracks = track_context(root, resource, version)
            if resource == "npc":
                sheets = npc_sheets(cues, tracks, npc_aux, version)
            else:
                if resource == "music":
                    sheets = music_sheets(cues, tracks)
                else:
                    layout = read_json(root / "worksheet-inputs/radio-episodes.json")
                    report["talk_original_index"] = {"audio_tracks": len(layout),
                                                     "not_in_catalog": sorted(layout.keys() - cues.keys())}
                    sheets = radio_sheets(cues, tracks, layout)
            report[resource] = output_kit(staging, resource, sheets, cues)
            print(resource, report[resource], flush=True)
        write_json(staging / "AUDIT.json", report)
        table = ["| Resource | Worksheets | Editable rows | Download | Index | Preview |", "| --- | ---: | ---: | --- | --- | --- |"]
        for rid in ("npc", "music", "radio"):
            row = report[rid]
            archive = f"translation-kit.{rid}.zip"
            table.append(f"| {rid} | {row['worksheets']:,} | {row['editable_rows']:,} | [ZIP]({archive}) | [Index](index.{rid}.tsv) | [TSV](preview/{rid}/{row['preview']}) |")
        (staging / "README.md").write_text(GUIDE + "\n" + "\n".join(table) + "\n", encoding="utf-8")
        (staging / "SHA256SUMS.txt").write_text("".join(
            f"{checksum(path)}  {path.relative_to(staging).as_posix()}\n"
            for path in sorted(staging.rglob("*")) if path.is_file()), encoding="utf-8")
        staging.rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_root_arg(parser)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        export(args.root, args.out)
    except (ValueError, OSError, KeyError, sqlite3.Error) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
