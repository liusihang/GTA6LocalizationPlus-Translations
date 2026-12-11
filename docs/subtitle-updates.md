# GameSub subtitle update protocol 1

```mermaid
flowchart LR
    C[Original catalog: cue_id and source_rev] --> B[Build effective subtitles]
    L[l10n base and accepted worksheet overrides] --> B
    P[Previous published index and verified baseline] --> B
    B --> Z[One install ZIP per language]
    B --> I[Release index, resource baselines and patches]
    I --> U[Offline GameSub subtitle updater]
    U --> S[GameSub/languages/locale/resource.sqlite]
    R[Independent recognition resources] --> W[GameSub worker]
    S --> W
    W --> H[Veyra and optional HUD]
```

The player, recognition resources, and translated subtitles have separate release
cycles. Translation validity follows the catalog's `source_rev`. A release tag
names a collection of assets and never stands in for the source revision.

The stream key is `(locale, resource_id, tier)`. Each stream starts
at `resource_revision=1`. It advances only when the effective subtitles or
their runtime structure change. An approved pack excludes drafts; a community
pack can show them. These tiers describe publication policy, not professional
review. An old release index cannot roll a newer installation back.

The drop-in ZIP keeps `<locale>/pack.json` and `<locale>/<resource_id>.sqlite`.
Schema 1 readers can still select the six existing columns from
`subtitle_cue`. Update-capable builds add a unique indexed `cue_id`, an integer
`source_rev`, and these `meta` fields: `subtitle_db_format=1`,
`resource_revision`, and `structure_sha256`. `language`, `resource_id`,
`pack_tier`, and `audio_revision` identify the stream and compatible recognition
library. The legacy `subtitle_revision` field records the build that wrote the
SQLite image; the updater uses `resource_revision`.

`index.json` keeps the existing bundle descriptors and adds
`update_format=1`, `minimum_player_api=1`, and `locale_fallbacks`. Each stream row
has its latest resource revision, structure hash, one `baseline`, and a list of
`patches`. Both asset descriptions contain the filename, URL, SHA-256, compressed
and uncompressed sizes, and exact start/end revisions. A baseline is a gzip
file containing one SQLite database. Its start and end revisions both identify
the installed version. Patch assets are gzip files containing one JSON object:

```json
{
  "patch_format": 1,
  "locale": "ko",
  "resource_id": "radio",
  "pack_tier": "approved",
  "audio_revision": "example-audio-generation",
  "structure_sha256": "<64 lower-case hexadecimal digits>",
  "from_revision": 104,
  "to_revision": 105,
  "changes": [
    {"op": "set_translation", "cue_id": "radio_example_c001", "source_rev": 1, "text": "한국어 자막"},
    {"op": "clear_translation", "cue_id": "radio_example_c002", "source_rev": 2}
  ]
}
```

The hash covers the ordered cue entries apart from translations, plus copied
runtime auxiliary tables. Changes to source, source revision, cue identities,
timing, speaker, auxiliary tables, or the audio revision require a new full
resource baseline. Thus an outdated translation is cleared in the new
baseline with the revised source; a translation-only withdrawal uses
`clear_translation` and leaves the entire source row in place.
The producer compares the actual previously released effective SQLite data
with the current output, so edits to drafts, notes, or unchanged coverage need
not produce a patch. A structural change closes the prior chain; otherwise
the latest index retains up to eight published patch links.

The updater checks its API version and matches the release row against the
installed recognition library. It chooses the cheapest valid forward path by
compressed bytes, bounded by the size of a complete baseline. It verifies
each file before use. The entire patch chain and its installed revision are
committed in one transaction. A full baseline is checked in a temporary file
and replaces the target only after all checks pass. A bad patch falls back to
the single resource baseline. If that baseline also fails validation, the
prior installation stays in place. HTTPS release URLs and SHA-256 cover
transport and content integrity; this protocol trusts the publisher operating the
chosen release index and has no separate offline signing key.

In Veyra, open **Settings → LocalizationPlus → Check subtitle updates**.
It checks the currently selected subtitle language. If the language is set to
**Automatic**, it uses the same language the subtitle worker resolves from the
interface preference. The settings page can show other published choices from
the optional `locales` map (locale code to native display name); each entry must
have an approved pack. Selecting a language does not download another language
or its display fallback. The separate **Check subtitle component updates**
action checks the plugin and recognition data channel. Install matching
recognition data before installing subtitles bound to it.

For first install extract the selected language ZIP into `GameSub/languages/`
or run the updater with that locale. A legacy SQLite lacks a dependable mapping
to the stable cue IDs. It continues to play as before and is upgraded once
by installing a verified baseline compatible with the same recognition bank.
No row IDs, time codes, or displayed text are used to infer the mapping.
Keep the original ZIP if you want to revert to the old edition manually.

To locally build and verify, using the previous published index if available:

```sh
python3 tools/build_pack.py --out dist --revision 1.1.0 --submissions approved \
  --submission-base HEAD --updates --bundle-only --translated-resources-only \
  --previous-dir previous --release-tag v1.1.0
python3 tools/verify_pack.py dist
```

Omit `--previous-dir` for the first protocol-1 release. The directory must hold the
last published `index.json`; the builder reuses local verified copies of the
old baselines or downloads them using their published descriptors. Use a fresh
output directory for each build. The release workflow verifies and uploads
artifacts before publishing; earlier release objects must remain downloadable
while an index links to their patches. CI checks new contributions against the
PR base commit and writes `outdated.json` alongside the build.

For whole-resource selection, the registered fallbacks are currently
`es-419 → es` and `zh-Hant → zh-Hans`. If a selected resource lacks an
individual translation, that cue displays the original. The GameSub contract
test checks the runtime fallback table against this repository's registry.
