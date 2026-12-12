# Specification & Cross-Repository Contract (v1)

This document defines the subtitle pack contract for compatible Veyra builds.

- [Veyra](https://github.com/Likely7/Veyra-NRVideo/tree/main): official player releases from the upstream `main` branch.
- [Veyra-LocalizationPlus](https://github.com/liusihang/Veyra-LocalizationPlus): shared audio fingerprint libraries and early feature builds for internal testing.
- [GTAVI-LocalizationPlus-Translations](https://github.com/liusihang/GTAVI-LocalizationPlus-Translations): subtitle source data, validation, and language pack releases. The team maintains `zh-Hans` and selected `zh-Hant` subtitles; other locales are open to community contributions.

Any breaking change requires bumping `schema_version` and updating the pack builder and player together. Drop-in loading described in Section 5 requires a player build that implements that contract.

---

## 1. Locale Identifiers (BCP-47)

- Valid locale tags must match:
  ```regex
  ^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8}){0,3}$
  ```
- Path separators (`/`, `\`), `..`, whitespace, and non-ASCII characters are strictly forbidden in locale identifiers.
- Canonical examples: `zh-Hans`, `zh-Hant`, `es-419`, `es`, `pt-BR`, `ja`, `ko`, `fr`, `de`, `ru`.
- Directory names under `l10n/<locale>/` and `GameSub/languages/<locale>/` must use the canonical BCP-47 spelling (case-insensitive matching is allowed only when looking up normalized candidates, never creating colliding folders).

---

## 2. Cue Identity & Revision Rules (Immutable Contract)

1. **`cue_id` is globally unique and permanently immutable.**
   - Format: `^[a-z0-9][a-z0-9_-]{1,95}$`.
   - **Timing adjustment** (`start_ms` / `end_ms`) on the same line **keeps** the same `cue_id` and **keeps** `source_rev` unchanged.
   - **Minor non-semantic typo/punctuation fix** in `source_text` **keeps** `cue_id` and **keeps** `source_rev` unchanged.
   - **Semantic source change** (meaning, speaker intent, or wording change that invalidates existing translations) **keeps** `cue_id` and **increments** `source_rev` (`int >= 1`). Existing translations with a lower `source_rev` automatically become `outdated` without touching any file in `l10n/`.
   - **Split or merge of lines** must assign **new** `cue_id`s (never renumber subsequent cues) and append every removed `cue_id` to `unit.json`'s `retired_ids`.
2. **Retired IDs must never be reused.** Validation fails if any active `cue_id` appears in `retired_ids`.

---

## 3. Repository Source & Translation Schemas (v1)

All text data files use UTF-8 (no BOM), LF (`\n`) line endings, and canonical key order for clean Git diffs.

### 3.1 `config/locales.json`
Declares registered locales, native names, optional same-language fallback chains, and soft reading-speed (CPS) warning thresholds:
```json
{
  "schema_version": 1,
  "locales": {
    "zh-Hans": { "native_name": "简体中文", "fallback": [], "cps_warn": 15 },
    "zh-Hant": { "native_name": "繁體中文", "fallback": ["zh-Hans"], "cps_warn": 15 },
    "es-419":  { "native_name": "Español (Latinoamérica)", "fallback": ["es"], "cps_warn": 20 }
  }
}
```

### 3.2 `catalog/<resource_id>/resource.json`
Binds source cues to a GameSub recognition resource (`radio`, `music`, `npc`, `police_unified`, etc.) and its exact `audio_revision`:
```json
{
  "schema_version": 1,
  "resource_id": "radio",
  "audio_revision": "demo-audio-rev-v1",
  "tracks": {
    "fictional_demo_radio_01": {
      "title": "Original Demo - Episode 01",
      "duration_ms": 12000,
      "source_kind": "radio"
    }
  }
}
```

Large resources can keep track metadata in shards. Add `"track_shards": ["clip-00.json", ...]` to `resource.json`; each listed file in `catalog/<resource_id>/tracks/` is an object with the same `audio_id` keys and values as `tracks`. An `audio_id` must appear only once across the inline map and all shards.

### 3.3 `catalog/<resource_id>/speakers.json` (optional per resource)
Defines canonical speaker slugs so `cues.jsonl` uses stable IDs rather than hardcoded English labels:
```json
{
  "schema_version": 1,
  "speakers": {
    "host": { "default_name": "Host", "description": "Overnight radio show host" },
    "caller": { "default_name": "Caller", "description": "Listener calling in by phone" }
  }
}
```

### 3.4 `catalog/<resource_id>/<group>/<unit>/unit.json`
```json
{
  "schema_version": 1,
  "unit_id": "radio/original-demo/episode-01",
  "title": "Original Demo - Episode 01",
  "source_language": "en",
  "retired_ids": []
}
```

### 3.5 `catalog/<resource_id>/<group>/<unit>/cues.jsonl`
One JSON object per line, sorted by `(audio_id, start_ms, end_ms, cue_id)`. Required fields:
- `cue_id` (`str`): globally unique immutable ID
- `audio_id` (`str`): must exist in `resource.json -> tracks`
- `start_ms` (`int`): `>= 0`
- `end_ms` (`int`): `start_ms < end_ms <= tracks[audio_id].duration_ms`
- `source_language` (`str`): BCP-47 tag of this cue's spoken language (supports mixed-language episodes)
- `speaker` (`str`): canonical speaker ID (or `""` if unknown/unattributed)
- `source_text` (`str`): non-empty source transcript line
- `context` (`str`): translator context/tone note (may be `""`)
- `source_rev` (`int`): positive integer starting at `1`

Optional fields: `max_chars` (`int`), `flags` (`list[str]`).

A timed instrumental notice can use empty `source_text` with `flags: ["instrumental"]`. An existing localized notice belongs in `l10n/` like other translations; an untranslated notice can remain blank.

### 3.6 `l10n/<locale>/locale.json`
```json
{
  "schema_version": 1,
  "locale": "es-419",
  "native_name": "Español (Latinoamérica)",
  "maintainers": [],
  "notes": ""
}
```

### 3.7 `l10n/<locale>/<resource_id>/<group>/<unit>.jsonl`
Contains **only translated cues** (no empty placeholders, no duplicated timing, no duplicated `source_text`), ordered to match `cues.jsonl`:
```json
{"cue_id":"demo_radio_01_c001","source_rev":1,"text":"Estás escuchando el turno nocturno.","status":"approved"}
```
Fields:
- `cue_id` (`str`): must exist in the corresponding `cues.jsonl` (and never duplicated within the file)
- `source_rev` (`int`): source revision this translation was authored/reviewed against
- `text` (`str`): non-empty translated subtitle text (no NUL or disallowed control characters; `\n` allowed for intentional line breaks)
- `status` (`str`): `"approved"` or `"draft"`
- Optional: `note` (`str`)

**Effective state calculation during validation & packing**:
- No entry in `l10n` → **untranslated**
- Entry exists with `l10n.source_rev < catalog.source_rev` → **`outdated`** (treated as needing re-review; excluded from `approved` packs)
- Entry exists with `l10n.source_rev > catalog.source_rev` → **validation error**
- Entry exists with `l10n.source_rev == catalog.source_rev` and `status == "draft"` → **`draft`**
- Entry exists with `l10n.source_rev == catalog.source_rev` and `status == "approved"` → **`approved`**

### 3.8 `glossary/<locale>.csv`
UTF-8 CSV (LF, header required):
```csv
source,target,context,status,note
```
- `status`: `approved` or `proposed`.
- The reference CSVs under `glossary/official/` use the same columns and include game text labels or public source links in `note`. Glossaries are for translators; they do not populate runtime subtitle databases.

### 3.9 Worksheets and submissions

- `worksheets/translation-kit.<resource>.zip` contains editable UTF-8 TSV files and `INDEX.tsv`. The first three columns are source, Simplified Chinese reference, and translation. The remaining columns preserve the group and source identifiers. Radio and NPC sheets can contain multiple audio tracks and catalog units.
- Upload the original worksheet as `submissions/<locale>/<filename>.tsv` or `submissions/<locale>/<category>/<filename>.tsv`. Only one category level is allowed. The kit index `INDEX.tsv` is ignored. Moving a worksheet between these layouts preserves per-cue history. The build reads the target language from the directory and maps translations using `unit_id` and `cue_id`. It checks `source_rev` against the source and reads only nonblank `translation` cells on `translate` rows. Duplicate translations of the same cue in a language, edits to `context-only` rows, and stale edits fail the check per locale and cue. Unchanged older revisions stay in Git, are listed in the build report, and do not appear as translated text. Use an explicit clear operation to withdraw a published override.
- The pull-request build uses draft status for submitted edits, and the build after merge uses approved status. The build combines the baseline JSONL and accepted TSV entries in memory; it does not rewrite repository data. `worksheet-inputs/` contains versioned grouping and display metadata for regenerating the downloads.

---

## 4. GameSub SQLite Language Pack Contract

Output SQLite files must pass `PRAGMA integrity_check` and remain 100% compatible with existing `Veyra-LocalizationPlus` `main` (`scripts/gamesub/python/gamesub/resources.py`, `fingerprint.py`, `unified_fingerprint.py`).

### 4.1 Required Tables & Index
```sql
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE subtitle_cue(audio_id TEXT, a REAL, b REAL, src TEXT, zh TEXT, speaker TEXT);
CREATE INDEX cue_time ON subtitle_cue(audio_id, a);
```

### 4.2 Required `meta` Keys
| Key | Value |
| --- | --- |
| `resource_id` | Exact GameSub resource ID (must match fingerprint DB `meta.resource_id`) |
| `audio_revision` | Exact audio fingerprint revision (must match fingerprint DB `meta.audio_revision`) |
| `subtitle_revision` | Release/build revision string (e.g. `0.1.0`) |
| `language` | Target BCP-47 locale (e.g. `es-419`) |
| `pack_tier` | `approved` or `community` |
| `schema_version` | `1` |

### 4.3 Cue Population & Fallback Semantics
- Every cue in `catalog/<resource_id>/**/cues.jsonl` is inserted into `subtitle_cue` with:
  - `a = start_ms / 1000.0`
  - `b = end_ms / 1000.0`
  - `src = source_text`
  - `speaker = speaker` (resolved display name or canonical speaker value; empty string if none)
  - `zh`:
    - In `tier = "approved"` builds: populated **only** for cues whose effective state is `approved`; all `draft`, `outdated`, and untranslated cues MUST set `zh = ""`.
    - In `tier = "community"` builds: populated for cues whose effective state is `approved` or `draft`; `outdated` and untranslated cues MUST set `zh = ""`.
- **Never drop untranslated rows** and **never copy `src` into `zh`**: GameSub runtime (`translated_text || source_text`) relies on `zh = ""` to fall back cleanly to `src` while knowing whether a translation exists for bilingual mode.
- Auxiliary tables (`npc_group*` and `npc_cue_origin` for `npc`, `subtitle_sources` for `police_unified`): when building packs for resources that require auxiliary tables, preserve those tables unchanged alongside `subtitle_cue`.
- The repository provides these tables as `pack-inputs/<resource_id>.sqlite.gz`. The builder unpacks them into a temporary directory and verifies `resource_id` and `audio_revision` before use.

---

## 5. Upstream Veyra Drop-In Loading & Fallback Rules

### 5.1 Drop-In Directory Convention
Installed user language packs live under `<GameSubRoot>/languages/<locale>/`:
```text
<GameSubRoot>/
├── resources.json
└── languages/
    └── <locale>/
        ├── <resource_id>.sqlite   # e.g. radio.sqlite, music.sqlite, npc.sqlite, police_unified.sqlite
        └── pack.json              # optional metadata: { "schema_version": 1, "locale": "...", "native_name": "...", "pack_tier": "...", "subtitle_revision": "..." }
```

- Portable/installed layouts check `<portableRoot>/GameSub` before `<appDir>/GameSub` (consistent with `resolveGameSubPaths` in `src/ui/GameSubDatabase.h`).
- Existing `resources.json` entries and legacy `Radio_library_CHS.sqlite` / `Radio_library_CHT.sqlite` / `library.sqlite` continue to work unchanged.
- Independent GameSub plugin updates (`update_manager.py`) only touch `ui/` and `app/gamesub/` and never overwrite `languages/`.

### 5.2 Per-Resource Resolution Order for Requested `language`
Given a resource `rid` (with optional `resources.json` `subtitles` map) and requested BCP-47 `language`:

1. Build candidate list:
   - Exact locale (e.g. `es-419`)
   - Parent subtags by stripping trailing `-subtag` (e.g. `es-419` → `es`)
   - Only for Chinese scripts: `zh-Hant` ↔ `zh-Hans` remains supported through existing `resources.json` `default` fallback.
2. For each candidate `cand` in order:
   - Check `<root>/languages/<cand>/<rid>.sqlite` first.
     - If the file exists, validate `meta.resource_id` and `meta.audio_revision` against the resource's fingerprint DB (and `subtitle_cue` schema).
     - If valid → load it (`subtitle_source_only = False`).
     - If invalid or `audio_revision` mismatches → **do not fail startup**; record a structured non-fatal issue (`channel=rid`, reason) and continue fallback.
   - Next check `resources.json`'s `subtitles[cand]` (case-insensitive normalized key lookup). If present and valid → load it (`subtitle_source_only = False`).
3. If no candidate matched:
   - Open `resources.json`'s `subtitles["default"]` (if configured) so cue timings and `src` remain available (fingerprint `tracks.sqlite` does not store `cue` rows).
   - If the requested `language` is Chinese (`zh-Hans` or `zh-Hant`), keep existing behavior (`subtitle_source_only = False`).
   - If the requested `language` is **non-Chinese** (e.g. `es-419`, `ja`, `fr`) and the fallback DB is not of that language family, set **`subtitle_source_only = True`** so `Library.cues()` returns `(a, b, src, "", speaker)`. This guarantees a non-Chinese player never sees unexpected Chinese subtitles on untranslated channels while still receiving clean original-language captions.

### 5.3 Host Preference & UI Rules (`Veyra-LocalizationPlus`)
- Preference key: `gameSubLanguage` (string, default `"auto"`).
  - `"auto"` preserves exact legacy behavior: `zh-TW` UI → `zh-Hant`, `zh-CN` UI → `zh-Hans`; for other UI languages, selects an installed matching pack if present, otherwise falls back to `zh-Hans`.
  - Any valid BCP-47 string explicitly selects that language pack independently of Veyra's UI language.
- Existing `gameSubDisplayMode` (`0`/`1`/`2`) and per-channel `*DisplayMode` (`-1`/`0`/`1`/`2`) keys and numeric meanings remain unchanged.
- Changing `gameSubLanguage` clears current captions/pending matches and restarts the sidecar cleanly (never mixing two language libraries).

---

## 6. Release Assets & `index.json` (Schema v1)

Every tagged release publishes:
- One `pack.<locale>.zip` per language (extracts directly into `GameSub/languages/` as `<locale>/<resource_id>.sqlite` + `<locale>/pack.json`)
- `SHA256SUMS.txt`
- `index.json`:
  ```json
  {
    "schema_version": 1,
    "generated_at": "2026-12-08T00:00:00Z",
    "repository": "liusihang/GTAVI-LocalizationPlus-Translations",
    "release_tag": "v0.1.0",
    "packs": [
      {
        "locale": "es-419",
        "native_name": "Español (Latinoamérica)",
        "resource_id": "radio",
        "audio_revision": "demo-audio-rev-v1",
        "subtitle_revision": "0.1.0",
        "tier": "approved",
        "coverage": { "approved": 1, "draft": 1, "outdated": 1, "untranslated": 1, "total": 4 },
        "sqlite": null,
        "bundle_zip": { "filename": "pack.es-419.zip", "url": "", "sha256": "...", "bytes": 4096 },
        "srt_zip": null
      }
    ]
  }
  ```

Tagged builds use `--bundle-only`. Both `sqlite` and `srt_zip` are `null`; the database is available inside `bundle_zip` at `<locale>/<resource_id>.sqlite`. Local builds without `--bundle-only` still produce standalone SQLite files and, unless `--skip-srt` is set, SRT archives. With `--translated-resources-only`, the builder includes only resources with translation rows for a requested locale.

---

## 7. Repository files

- **Zero-dependency tools**: everything under `tools/` must run on Python 3.11+ standard library only (`json`, `csv`, `sqlite3`, `hashlib`, `zipfile`, `argparse`, `pathlib`, `re`, `unittest`).
- Keep generated player databases and bundles in build artifacts or Releases. Git stores the worksheet downloads and compressed auxiliary inputs used to reproduce the build.

The [subtitle update protocol](docs/subtitle-updates.md) defines resource revisions, patch assets and baseline migration.
