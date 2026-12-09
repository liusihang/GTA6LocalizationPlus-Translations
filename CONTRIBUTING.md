# Contributing subtitles / 参与字幕翻译

## Download, translate, and upload

1. Pick a resource from the [download table](README.md). Open `INDEX.tsv` inside the ZIP, then choose one worksheet. If a translation already exists under [`submissions/`](submissions/), start from that file so existing translations are preserved.
2. Open the TSV in Excel or LibreOffice. If prompted, use UTF-8 and a tab delimiter. Fill in `translation` on rows marked `translate`; leave any lines you skip blank. Preserve the original text, context, filename, and the `unit_id`, `cue_id`, and `source_rev` columns.
3. In your fork, open `submissions/<locale>/` and use **Add file → Upload files** to upload the same TSV. For Latin American Spanish, use [`submissions/es-419/`](submissions/es-419/). Open a pull request with your target language and group title. The accepted locale codes are listed in [`config/locales.json`](config/locales.json).
4. Check **Checks** on the pull request for validation results. The workflow produces a ZIP and SQLite preview in the run's **Artifacts**. Merged submissions are included in the next approved database build.

Check the [official glossary and community terms](glossary/) for names and recurring terms in your language. If the original text or timing needs a correction, report it with the `cue_id` so the source can be updated separately.

## 下载、翻译、上传

1. 在 [README 的下载表](README.md) 选择资源，打开 ZIP 里的 `INDEX.tsv`，按对话、歌曲或节目选择一张表。如果 [`submissions/`](submissions/) 的目标语种下已有同名译文，下载那份继续改，保留已有译文。
2. 用 Excel 或 LibreOffice 打开 TSV（UTF-8、制表符分隔）。只给标为 `translate` 的行填写 `translation`；不翻的句子留空。`context-only` 行用来读上下文。保留文件名、原文和 `unit_id`、`cue_id`、`source_rev`。
3. 在你的仓库分支打开 `submissions/<语种>/`，用 **Add file → Upload files** 上传同名原文件，再发起 Pull Request，标题写明目标语言和分组。例如拉美西语上传到 [`submissions/es-419/`](submissions/es-419/)。语种代码见 [`config/locales.json`](config/locales.json)。
4. 在 Pull Request 的 **Checks** 查看自动校验结果。在对应构建的 **Artifacts** 下载预览 ZIP 和 SQLite。合并后，程序会把译文纳入正式数据库。

翻译专名时，先查目标语言的[游戏官方译名](glossary/)，再看社区术语。听写、断句或时间轴有问题时，附上 `cue_id` 反馈即可。

## For maintainers / 维护者

Review meaning, tone, terminology, and timing before merging. Keep source changes separate from translations. Bump `source_rev` when a meaning change makes a translation stale; keep the ID and revision for timing-only or typographic fixes. See [the specification](SPEC.md) for the file and database contracts.
