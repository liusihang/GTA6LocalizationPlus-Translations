# Contributing subtitles / 参与字幕翻译

## Submit a translation

1. **Choose a worksheet.** Download a ZIP from the [README](README.md) and select a group in `INDEX.tsv`. If your language already has the same worksheet in [`submissions/`](submissions/), continue from that file.
2. **Translate.** Use your preferred AI tool, translate manually, or combine both. Refer to the original text, Chinese reference, context, and [glossary](glossary/) as needed. Open TSV files as UTF-8 with a tab delimiter. Fill `translation` only on `translate` rows; leave `context-only` rows unchanged. Keep filenames, source text, `unit_id`, `cue_id`, and `source_rev` unchanged.
3. **Open a Pull Request.** Upload the TSV under `submissions/<locale>/` in your fork. Keep the filename and optionally its category folder, e.g. `submissions/ko/clips/clip-00.tsv` or `submissions/ko/clip-00.tsv`. Submit each translated cue only once. Omit `INDEX.tsv` and the ZIP itself. Latin American Spanish uses [`submissions/es-419/`](submissions/es-419/). Find supported language codes in [`config/locales.json`](config/locales.json). In the [PR template](.github/pull_request_template.md), describe your tools, translation steps, and human review (if any).
4. **Check the build.** GitHub Actions validates the files and produces preview ZIP/SQLite files in the run's **Artifacts**. Merged translations are included in subsequent builds.

Partial translations are welcome. To correct source transcription, segmentation, or timing, open an issue with the relevant `cue_id`.

**Quality and licensing:** Automated checks validate data format and compatibility, not linguistic accuracy. By submitting, you license the original translation text you have rights to under **[CC BY-SA 4.0](LICENSE-TRANSLATIONS.md)**. Project-owned code is **[GPL-3.0](LICENSE)**.

## 提交译文

1. **选择工作表。** 从 [README](README.md) 下载工作包，在 `INDEX.tsv` 中选择分组。如果目标语种在 [`submissions/`](submissions/) 中已有同名工作表，请在现有版本上继续修改。
2. **完成翻译。** 可以使用自己选择的 AI，也可以人工翻译或混合使用。按需参考原文、简中译文、上下文和[术语表](glossary/)。以 UTF-8、制表符分隔格式打开 TSV。只填写 `translate` 行的 `translation` 列，保留 `context-only` 行以及文件名、原文、`unit_id`、`cue_id` 和 `source_rev`。
3. **提交 PR。** 将工作表上传至 Fork 中的 `submissions/<语种>/`。可直接提交原文件，也可保留一层分类目录，如 `submissions/ko/clip-00.tsv` 或 `submissions/ko/clips/clip-00.tsv`。每条译文只提交一次，无须上传 `INDEX.tsv` 或 ZIP。拉美西语使用 [`submissions/es-419/`](submissions/es-419/)，语种代码见 [`config/locales.json`](config/locales.json)。在 [PR 模板](.github/pull_request_template.md)中说明使用的工具、翻译过程及人工审校情况（如有）。
4. **查看构建结果。** GitHub Actions 自动校验，并将预览 ZIP/SQLite 保存至运行记录的 **Artifacts**。合并的译文进入后续构建。

支持部分完成的译文。如需修正原文听写、断句或时间轴，请附对应 `cue_id` 提交 Issue。

**质量与许可：** 自动检查只验证数据格式和兼容性，不评价翻译准确性。提交译文即表示同意将自己享有权利的原创译文按 **[CC BY-SA 4.0](LICENSE-TRANSLATIONS.md)** 授权；项目自有代码采用 **[GPL-3.0](LICENSE)**。

## Maintainer notes / 维护说明

Check worksheet paths, locale codes, translation-process details, and CI results before merging. Source corrections should be separate from translation updates. Increment `source_rev` for semantic changes; retain it for timing or punctuation corrections. See [SPEC.md](SPEC.md).

合并前核对工作表路径、语种代码、翻译方式说明和 CI 结果。原文修订与译文更新分别处理；语义修改递增 `source_rev`，仅修改时间轴或标点时保留原修订号。详见 [SPEC.md](SPEC.md)。

The worksheet is the override for its own `locale + cue_id`. If an accepted
worksheet already owns a cue, update that row in your PR. For a cue without a
worksheet override, the corresponding entry under `l10n/` is its baseline.
Blank cells skip translation. To withdraw an accepted override, keep the row and
the current `source_rev`, add an `operation` column, write `clear_translation` in
that row, and leave its translation cell blank. Keep existing nonblank entries for
other cues. To revise a stale translation, start from the current original and
use the matching `source_rev`. A worksheet with older unchanged entries can still
be submitted.

已有工作表覆盖的字幕请直接更新该表的相应行；其他字幕以 `l10n/` 为基线。
空白单元格表示跳过。撤回已接受的覆盖译文时，保留该行及当前 `source_rev`，
新增 `operation` 列，在该行填 `clear_translation` 并将译文留空。不要删掉
其他已接受的译文。只有实际重译的行需要匹配当前原文修订。
