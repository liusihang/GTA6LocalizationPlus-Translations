# GTA6LocalizationPlus Translations

Community subtitles for [Veyra LocalizationPlus](https://github.com/liusihang/Veyra-LocalizationPlus): radio, music, NPC dialogue, and police dispatch.

[简体中文](#参与字幕翻译) · [Contributing](CONTRIBUTING.md) · [Glossary / 术语表](glossary/) · [Data specification](SPEC.md) · [Language packs](https://github.com/liusihang/GTA6LocalizationPlus-Translations/releases)

**Download a grouped worksheet → translate with your own AI (or manually) → disclose your process in a Pull Request → GitHub validates the data and builds language packs.**

**Bring your own tools.** LocalizationPlus provides source materials, a contribution platform, technical validation and packaging. Contributors choose their own AI models and translation workflow, and are responsible for the linguistic quality of their submissions. Native-speaker review is encouraged but not required to submit; state your actual review status in the PR template.

| Resource | Download | How the worksheets are arranged |
| --- | --- | --- |
| Radio / 电台 | [Radio worksheets](worksheets/translation-kit.radio.zip?raw=1) | Complete podcast and talk episodes; other clips by station and segment type |
| Music / 音乐 | [Music worksheets](worksheets/translation-kit.music.zip?raw=1) | One song per sheet, with title, artist, and lyrics in time order |
| NPC | [NPC worksheets](worksheets/translation-kit.npc.zip?raw=1) | Conversation groups, roles, and clip order |
| Police dispatch / 警频 | [Police worksheets](worksheets/translation-kit.police_unified.zip?raw=1) | Clip batches indexed by audio track |

Open the archive's `INDEX.tsv` and pick a sheet. Use the original text, Chinese reference and context with any AI tool you choose (or translate without AI), then fill only the `translation` column on rows marked `translate`. Upload the same TSV in a pull request to `submissions/<locale>/`, such as [`submissions/es-419/`](submissions/es-419/). **The [PR template](.github/pull_request_template.md) asks how you translated, what tools you used and whether a human or native speaker reviewed the result.** See the [contribution guide](CONTRIBUTING.md) for the upload steps.

The pull request builds preview databases. After merge, GitHub rebuilds distributable databases; tagged versions are attached to [Releases](https://github.com/liusihang/GTA6LocalizationPlus-Translations/releases). Every pack identifies the audio revision it matches. **Automated checks verify technical compatibility, not translation accuracy.** The `approved` label in a pack means accepted for inclusion, **not** linguistically certified or necessarily reviewed by a native speaker.

## 参与字幕翻译

**下载按语境分组的表格 → 用自己的 AI 或人工翻译 → 在 PR 说明翻译过程 → 自动校验并构建语言包。**

**自备翻译工具。** LocalizationPlus 只提供原始资料、贡献平台、技术校验和语言包构建；贡献者自行选择 AI 模型与翻译方法，并对提交译文的语言质量负责。鼓励母语者审校，但未审校的译文也可以提交，只需如实说明。

从上表下载工作包，在 `INDEX.tsv` 选一张表，用 Excel 或 LibreOffice 打开。结合原文、简中参考和语境，使用自己选择的 AI 或人工翻译，只给标为 `translate` 的行填写译文；`context-only` 行用来读前后文。

翻完将同名 TSV 上传到对应的 [`submissions/`](submissions/) 语种目录并发起 Pull Request。你可以只翻几句，其他行留空。**PR 模板要求说明翻译方式、使用的 AI/工具和人工审校情况。** GitHub 会检查文件并生成预览数据库；合并后自动构建可分发数据库，打版本标签时上传到 [Releases](https://github.com/liusihang/GTA6LocalizationPlus-Translations/releases)。**自动校验不检查译文是否准确；语言包中的 `approved` 只表示被纳入发行，不代表获得平台的语言质量认证或一定经过母语审校。**

仓库里的 `catalog/` 保存原文和时间轴，`l10n/` 保存基准译文，`submissions/` 保存提交的工作表，`glossary/` 保存术语参考。具体操作见 [`CONTRIBUTING.md`](CONTRIBUTING.md)，数据和打包格式见 [`SPEC.md`](SPEC.md)。
