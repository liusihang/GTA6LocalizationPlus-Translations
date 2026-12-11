"""Export a subtitle editing sheet.

Tagged SRT uses numbered blocks with standard HH:MM:SS,mmm timing,
followed by a line containing exactly [cue_id rev=N], then the existing
translation (if any). Blocks are separated by a blank line. Keep the
tag and write your translation on the following line(s). A tag without
translation is skipped on import. Use TSV when you also need the
source transcript and context. Release SRT files omit these tags.
"""

import csv
from pathlib import Path

from _common import SHEET_HEADER, sheet_parser, srt_stamp, srt_text, state, unit_parts
from validate import require_canonical, validated


def main(argv=None):
    parser = sheet_parser(__doc__)
    parser.add_argument("--format", choices=("tsv", "srt"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        unit_parts(args.unit)
        locale = require_canonical(args.locale)
        dataset = validated(args.root)
        if args.unit not in dataset.units:
            raise ValueError(f"unknown catalog unit: {args.unit!r}")
        cues = dataset.units[args.unit].cues.values()
        translations = dataset.translations.get((locale, args.unit), {})
        if args.format == "srt":
            contents = srt_text(
                (cue, "[" + cue["cue_id"] + f" rev={row['source_rev'] if row else cue['source_rev']}]" + ("\n" + row["text"] if row else ""))
                for cue in cues
                for row in (translations.get(cue["cue_id"]),)
            )
            args.out.write_text(contents, encoding="utf-8", newline="\n")
        else:
            with args.out.open("w", encoding="utf-8", newline="") as output:
                writer = csv.writer(output, dialect="excel-tab", lineterminator="\n")
                writer.writerow(SHEET_HEADER)
                for cue in cues:
                    row = translations.get(cue["cue_id"])
                    start, end = cue["start_ms"], cue["end_ms"]
                    writer.writerow((
                        cue["cue_id"], f"{srt_stamp(start)} --> {srt_stamp(end)}",
                        f"{(end - start) / 1000:.3f}", cue["speaker"], cue["context"],
                        cue["source_text"], row["text"] if row else "", state(cue, row),
                        row["source_rev"] if row else cue["source_rev"],
                    ))
    except (ValueError, OSError) as exc:
        parser.exit(1, f"error: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
