# GTA6LocalizationPlus Translations

Community subtitle translations for [Veyra LocalizationPlus](https://github.com/liusihang/Veyra-LocalizationPlus): radio, music, NPC dialogue, and police dispatch.

[简体中文](#参与字幕翻译) · [Contribution guide](CONTRIBUTING.md) · [Glossary / 术语表](glossary/) · [Data specification](SPEC.md) · [Language packs](https://github.com/liusihang/GTA6LocalizationPlus-Translations/releases)

**Download a worksheet → translate with your preferred tools → submit a Pull Request → build a language pack.**

| Resource | Download | Worksheet organization |
| --- | --- | --- |
| Radio / 电台 | [Radio worksheets](worksheets/translation-kit.radio.zip?raw=1) | Podcast and talk episodes; other clips grouped by station |
| Music / 音乐 | [Music worksheets](worksheets/translation-kit.music.zip?raw=1) | One song per sheet, with lyrics in time order |
| NPC | [NPC worksheets](worksheets/translation-kit.npc.zip?raw=1) | Conversations grouped by scene, speaker, and clip order |
| Police dispatch / 警频 | [Police worksheets](worksheets/translation-kit.police_unified.zip?raw=1) | Clip batches indexed by audio track |

Open `INDEX.tsv` in the downloaded ZIP and choose a sheet. Use AI, manual translation, or both. The original text, Simplified Chinese reference, and context are provided to support your work. Fill only the `translation` column on `translate` rows; you can submit a partial translation.

Upload the edited TSV to `submissions/<locale>/` in your fork (for example, [`submissions/es-419/`](submissions/es-419/)) and open a Pull Request. **Describe your translation process, tools, and review status in the [PR template](.github/pull_request_template.md).**

GitHub checks the submission format and builds preview databases. Merged translations are included in subsequent builds, with language packs published through [Releases](https://github.com/liusihang/GTA6LocalizationPlus-Translations/releases). The repository maintains source materials, technical validation, and packaging; translations are contributed by the community.

**Quality:** Community translations may vary in accuracy and fluency. Automated checks validate file structure and compatibility, not translation quality.

## 参与字幕翻译

**下载工作表 → 使用自己选择的 AI 或人工翻译 → 提交 Pull Request → 构建语言包。**

从上表下载所需工作包，打开 ZIP 内的 `INDEX.tsv`，选择节目、歌曲、对话或警频分组。工作表提供原文、简中参考和上下文。只填写标为 `translate` 的行的 `translation` 列，未翻译的行可以留空。

将 TSV 上传至 Fork 仓库中对应的 [`submissions/<语种>/`](submissions/) 目录并发起 PR。**在 [PR 模板](.github/pull_request_template.md)中说明翻译方法、所用工具和审校情况。**

GitHub 自动检查文件格式并生成预览数据库。合并的译文进入后续构建，语言包通过 [Releases](https://github.com/liusihang/GTA6LocalizationPlus-Translations/releases) 发布。仓库维护原始资料、技术校验和打包流程，译文由社区贡献者提供。

**质量说明：** 社区译文的准确性和自然度可能存在差异。自动检查只验证文件结构和兼容性，不评价翻译质量。

`catalog/` 保存原文和时间轴，`l10n/` 保存基准译文，`submissions/` 保存社区提交，`glossary/` 保存术语参考。详细规则见 [CONTRIBUTING.md](CONTRIBUTING.md) 和 [SPEC.md](SPEC.md)。

## License / 许可

Project-owned code and tools use **[GPL-3.0](LICENSE)**. Original community translations are shared under **[CC BY-SA 4.0](LICENSE-TRANSLATIONS.md)** to the extent contributors hold the rights. Third-party game source material is excluded.

自有代码与工具采用 **[GPL-3.0](LICENSE)**；贡献者享有权利的原创译文采用 **[CC BY-SA 4.0](LICENSE-TRANSLATIONS.md)**。第三方游戏原文等素材不属于上述授权范围。
