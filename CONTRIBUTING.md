# Contributing subtitles / 参与字幕翻译

## Download, translate, and upload

1. Pick a resource from the [download table](README.md). Open `INDEX.tsv` inside the ZIP, then choose one worksheet. If a translation already exists under [`submissions/`](submissions/), start from that file so existing translations are preserved.
2. Translate with **any AI tool of your choice or without AI**. Open the TSV in Excel or LibreOffice (UTF-8, tab delimiter). Give your AI the original text, Chinese reference and appropriate context if useful; verify or edit the output as you see fit. Fill only `translation` on `translate` rows; leave skipped lines blank. Preserve the original text, context, filename, and the `unit_id`, `cue_id`, and `source_rev` columns.
3. In your fork, open `submissions/<locale>/` and use **Add file → Upload files** to upload the same TSV. For Latin American Spanish, use [`submissions/es-419/`](submissions/es-419/). Open a pull request with your target language and group title. **Complete the [PR template](.github/pull_request_template.md): explain your translation workflow, AI tools/models (if any), references and human/native-speaker review status.** It is acceptable to state that no human review was performed. The accepted locale codes are listed in [`config/locales.json`](config/locales.json).
4. Check **Checks** on the pull request for validation results. The workflow produces a ZIP and SQLite preview in the run's **Artifacts**. Merged submissions are included in the next approved database build.

Check the [official glossary and community terms](glossary/) for names and recurring terms in your language. If the original text or timing needs a correction, report it with the `cue_id` so the source can be updated separately.

**Responsibility and review:** This repository offers source materials, submission infrastructure, automated technical checks and pack generation. Contributors are responsible for the linguistic quality of their submissions. Native-speaker review is welcome but is not claimed or enforced by the platform. CI checks file integrity and compatibility, **not** the meaning or naturalness of translations. A merged submission or `approved` pack is accepted for distribution; it does not certify linguistic accuracy.

## 下载、翻译、上传

1. 在 [README 的下载表](README.md) 选择资源，打开 ZIP 里的 `INDEX.tsv`，按对话、歌曲或节目选择一张表。如果 [`submissions/`](submissions/) 的目标语种下已有同名译文，下载那份继续改，保留已有译文。
2. **使用自己的 AI 工具，或直接人工翻译。** 用 Excel 或 LibreOffice 打开 TSV（UTF-8、制表符分隔）。可将英文原文、简中参考和上下文交给自己选择的 AI，再自行决定是否核对和润色。只给标为 `translate` 的行填写 `translation`；不翻的句子留空。`context-only` 行用于理解上下文。保留文件名、原文和 `unit_id`、`cue_id`、`source_rev`。
3. 在你的仓库分支打开 `submissions/<语种>/`，用 **Add file → Upload files** 上传同名原文件，再发起 Pull Request，标题写明目标语言和分组。**请填写 [PR 模板](.github/pull_request_template.md)：说明翻译步骤、使用的 AI 工具与模型（如有）、参考资料和人工/母语审校情况。** 没有人工审校也可以如实填写。例如拉美西语上传到 [`submissions/es-419/`](submissions/es-419/)。语种代码见 [`config/locales.json`](config/locales.json)。
4. 在 Pull Request 的 **Checks** 查看自动校验结果。在对应构建的 **Artifacts** 下载预览 ZIP 和 SQLite。合并后，程序会把译文纳入正式数据库。

翻译专名时，可以参考目标语言的[游戏官方译名](glossary/)和社区术语。听写、断句或时间轴有问题时，附上 `cue_id` 反馈即可。

**责任与审核：** 本仓库提供原始资料、提交通道、自动技术校验和语言包构建工具。贡献者对其提交译文的语言质量负责。鼓励母语审校，但平台不要求每份译文必须审校，也不对社区译文的准确性作保证。CI 只检查数据格式和兼容性，不判断译文含义是否准确、表达是否自然。PR 合并或语言包标记为 `approved`，仅表示已接受收录，不是语言质量认证。

## For maintainers / 维护者

Check the PR's language code, worksheet paths, technical validation results and translation-process disclosure. Do not describe CI success, a merged PR or an `approved` release as native-speaker verification. Linguistic feedback from volunteers is welcome but is not a prerequisite or a quality guarantee from the platform.

Keep source changes separate from translations. Bump `source_rev` when a semantic source correction makes translations stale; retain the ID and revision for timing-only or typographic fixes. See [the specification](SPEC.md) for the file and database contracts.

维护者确认语种、工作表路径、自动技术校验和贡献者对翻译流程的说明是否齐全。不要将 CI 通过、PR 合并或 `approved` 标签描述为母语审核认证。可以接受自愿的语言反馈，但平台不承担译文质量保证。原文修订与社区译文分开管理；具体格式见 [SPEC.md](SPEC.md)。
