# Translation contribution / 翻译贡献

> **Contributor-provided translations.** This repository provides source materials, a submission platform, automated technical checks and language-pack building tools. Contributors choose their own translation methods and are responsible for the language quality of what they submit. Automated checks and inclusion in a release do **not** certify linguistic accuracy or native-speaker review.
>
> **社区译文由贡献者提供。** 本仓库提供原始资料、提交通道、自动技术校验和语言包构建工具。贡献者自行决定翻译方法，并对其提交译文的语言质量负责。自动检查通过或译文被收录发布，**不代表**平台已核实翻译准确性或完成母语审核。

## 1. Language and scope / 目标语种与内容

- **Target locale / 目标语种（BCP-47，例如 `ko`、`es-419`）：**
- **Category / 类别：** Radio / Music / NPC / Police / Other
- **Worksheet file(s) / 工作表文件名：**
- **Scope / 范围：** Which episode, song, conversation or clip group? Approximately how many translated lines? / 哪一期节目、哪首歌或哪个片段组？大约多少句？

## 2. Translation process / 翻译过程

**How was the translation produced? / 使用了什么翻译方式？**（选择适用项）

- [ ] AI-assisted translation / 使用 AI 辅助翻译
- [ ] Human translation without AI / 人工翻译，未使用 AI
- [ ] Mixed or other approach / 混合或其他方式

**Tools and models used / 使用的工具与模型：**

<!-- List AI tools/models if used; otherwise write "None / 无". Approximate model version is fine if the exact version is unknown. 请写明使用的 AI 工具及模型；未使用则填写“无”，不知道具体版本可说明。 -->

**Workflow / 具体过程：**

<!-- Describe the steps, e.g. how text was batched, what instructions or context you gave your AI, how you revised its output, and whether you checked against original English. You need not disclose private prompts, API keys, personal data or accounts. 请说明分批方式、提供给 AI 的语境/要求、如何修改输出、是否核对英文原文等；不要公开私人提示词、密钥或个人信息。 -->

**References / 参考资料：**

<!-- E.g. original transcript, Simplified Chinese reference, official glossary, game context, other language resources. 例如英文原文、简中参考、官方术语表、游戏语境或其他资料。 -->

## 3. Human review / 人工审校情况

**Choose the most accurate statement / 按实际情况选择：**

- [ ] Reviewed by me as a native speaker of the target language / 我作为目标语言母语者已审校
- [ ] Reviewed by another native speaker / 由另一位目标语言母语者审校
- [ ] Reviewed by a non-native speaker / 已经非母语者人工检查
- [ ] Not reviewed by a human / 尚未经过人工审校

**What was reviewed, and any known limitations? / 审校范围与已知问题：**

<!-- State whether all lines or only a sample were reviewed, and note uncertain expressions, slang, context or terminology. Be transparent if you have not checked something. 请说明全部审校还是抽样，以及不确定的俚语、语境或专名；未经检查的部分如实标注即可。 -->

## 4. Submission checklist / 提交检查

- [ ] I edited only the `translation` cells on `translate` rows; I preserved the original filename, source text and metadata (including `unit_id`, `cue_id`, `source_rev`). / 只修改 `translate` 行的 `translation` 单元格，保留原文件名、原文和元数据。
- [ ] I started from an existing submission when updating the same worksheet, preserving previous lines I did not intend to replace. / 修改已有工作表时从现有提交继续，并保留不需要替换的译文。
- [ ] I described my translation method and human-review status accurately. / 已如实说明翻译方式与人工审校情况。

**Note / 说明：** A PR may contain AI-generated translations without native-speaker review, provided this is stated accurately. Repository maintainers perform technical checks; any linguistic assessment is voluntary and does not make the platform responsible for translation quality. / 未经母语审校的 AI 译文也可以提交，但必须如实说明；仓库维护主要针对技术格式，语言评价属于自愿协作，不构成平台对质量的保证。
