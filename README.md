# GTA6LocalizationPlus Translations

Community subtitles for [Veyra LocalizationPlus](https://github.com/liusihang/Veyra-LocalizationPlus): radio, music, NPC dialogue, and police dispatch.

[简体中文](#参与字幕翻译) · [Contributing](CONTRIBUTING.md) · [Glossary / 术语表](glossary/) · [Data specification](SPEC.md) · [Language packs](https://github.com/liusihang/GTA6LocalizationPlus-Translations/releases)

**Download a grouped worksheet → translate offline → upload the same TSV → GitHub validates it and rebuilds the subtitle databases.**

| Resource | Download | How the worksheets are arranged |
| --- | --- | --- |
| Radio / 电台 | [Radio worksheets](worksheets/translation-kit.radio.zip?raw=1) | Complete podcast and talk episodes; other clips by station and segment type |
| Music / 音乐 | [Music worksheets](worksheets/translation-kit.music.zip?raw=1) | One song per sheet, with title, artist, and lyrics in time order |
| NPC | [NPC worksheets](worksheets/translation-kit.npc.zip?raw=1) | Conversation groups, roles, and clip order |
| Police dispatch / 警频 | [Police worksheets](worksheets/translation-kit.police_unified.zip?raw=1) | Clip batches indexed by audio track |

Open the archive's `INDEX.tsv` and pick a sheet. Read the original and Chinese reference, then fill only the `translation` column on rows marked `translate`. Upload the same file in a pull request to `submissions/<locale>/`, such as [`submissions/es-419/`](submissions/es-419/). See [the contribution guide](CONTRIBUTING.md) for the upload steps.

The pull request builds preview databases. After merge, GitHub rebuilds the approved databases; tagged versions are attached to [Releases](https://github.com/liusihang/GTA6LocalizationPlus-Translations/releases). Every pack identifies the audio revision it matches.

## 参与字幕翻译

**下载按语境分组的表格 → 本地翻译 → 上传原文件 → 程序自动校验并重建数据库。**

从上表下载工作包，在 `INDEX.tsv` 选一张表，用 Excel 或 LibreOffice 打开。对照原文、简中参考和语境，只给标为 `translate` 的行填写译文；`context-only` 行用来读前后文。

翻完将同名 TSV 上传到对应的 [`submissions/`](submissions/) 语种目录并发起 Pull Request。你可以只翻几句，其他行留空。GitHub 会检查文件并生成预览数据库；合并后自动重建正式库，打版本标签时上传到 [Releases](https://github.com/liusihang/GTA6LocalizationPlus-Translations/releases)。

仓库里的 `catalog/` 保存原文和时间轴，`l10n/` 保存基准译文，`submissions/` 保存提交的工作表，`glossary/` 保存术语参考。具体操作见 [`CONTRIBUTING.md`](CONTRIBUTING.md)，数据和打包格式见 [`SPEC.md`](SPEC.md)。
