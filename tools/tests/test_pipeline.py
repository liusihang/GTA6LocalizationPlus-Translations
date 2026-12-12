"""End-to-end tests for the Schema v1 commands, using copies of the fictional fixture."""

from contextlib import closing
import csv
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

REPO = Path(__file__).resolve().parents[2]
UNIT = "radio/original-demo/episode-01"
LOCALE = "es-419"


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(TemporaryDirectory()))
        self.root = self.temp / "data"
        shutil.copytree(REPO / "examples", self.root)
        self.cues = self.root / "catalog" / UNIT / "cues.jsonl"
        self.translations = self.root / "l10n" / LOCALE / (UNIT + ".jsonl")

    def cli(self, script, *args, root=True, ok=True):
        command = [sys.executable, str(REPO / "tools" / (script + ".py"))]
        if root:
            command.extend(["--root", str(self.root)])
        result = subprocess.run([*command, *map(str, args)], cwd=self.temp,
                                capture_output=True, text=True, encoding="utf-8", check=False)
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True).strip()

    def start_history(self):
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Fixture")
        self.git("add", ".")
        self.git("commit", "-qm", "initial")

    def test_historical_submission_rows_validate_independently(self):
        sheet = self.root / "submissions" / LOCALE / "radio.tsv"
        sheet.parent.mkdir(parents=True)
        prefix = "unit_id\tcue_id\tsource_rev\tentry_mode\ttranslation\toperation\n"
        sample = self.read_rows(self.cues)
        rows = [f"{UNIT}\t{cue['cue_id']}\t{cue['source_rev']}\ttranslate\tHola\t\n" for cue in sample]
        sheet.write_text(prefix + "".join(rows), encoding="utf-8")
        self.start_history()
        self.edit_row(self.cues, 0, source_rev=2)
        self.edit_row(self.cues, 1, source_rev=2)
        rows[3] = rows[3].replace("Hola", "Adiós")
        sheet.write_text(prefix + "".join(rows), encoding="utf-8")
        out = self.temp / "dist"
        args = ("--out", out, "--revision", "test", "--updates", "--submissions", "approved",
                "--submission-base", "HEAD", "--catalog-base", "HEAD")
        self.cli("build_pack", *args)
        issues = json.loads((out / "outdated.json").read_text())
        self.assertEqual({r["cue_id"] for r in issues if r["origin"].startswith("submissions/")},
                         {sample[0]["cue_id"], sample[1]["cue_id"]})
        rows[0] = rows[0].replace("Hola", "Stale edit")
        sheet.write_text(prefix + "".join(rows), encoding="utf-8")
        self.assertIn("source_rev changed", self.cli("build_pack", *args, ok=False).stderr)

    def test_category_submission_keeps_history_across_moves(self):
        folder = self.root / "submissions" / LOCALE
        grouped = folder / "original-demo" / "episode-01.tsv"
        grouped.parent.mkdir(parents=True)
        (folder / "INDEX.tsv").write_text("sheet\tcategory\n")
        grouped.write_text("unit_id\tcue_id\tsource_rev\tentry_mode\ttranslation\n"
                           f"{UNIT}\tdemo_radio_01_c001\t1\ttranslate\tHola\n", encoding="utf-8")
        self.start_history()
        args = ("--out", self.temp / "dist", "--revision", "test", "--submissions", "draft",
                "--submission-base", "HEAD", "--updates")
        self.cli("build_pack", *args)
        flat = folder / grouped.name
        shutil.copyfile(grouped, flat)
        self.assertIn("also translated", self.cli("build_pack", *args, ok=False).stderr)
        grouped.unlink()
        self.edit_row(self.cues, 0, source_rev=2)
        self.cli("build_pack", *args)
        issues = json.loads((self.temp / "dist" / "outdated.json").read_text())
        self.assertTrue(any(row["origin"] == flat.relative_to(self.root).as_posix() for row in issues))
        flat.unlink()
        self.assertIn("keep the row", self.cli("build_pack", *args, ok=False).stderr)

    def test_category_submission_rejects_extra_levels_and_symlinks(self):
        folder = self.root / "submissions" / "fr" / "original-demo"
        nested = folder / "extra" / "episode.tsv"
        nested.parent.mkdir(parents=True)
        nested.write_text("invalid")
        args = ("--out", self.temp / "dist", "--revision", "test", "--submissions", "draft")
        self.assertIn("place worksheets", self.cli("build_pack", *args, ok=False).stderr)
        nested.unlink()
        (folder / "episode.tsv").symlink_to(self.cues)
        self.assertIn("place worksheets", self.cli("build_pack", *args, ok=False).stderr)

    def test_source_identity_history_and_retired_translation(self):
        self.start_history()
        sample = self.read_rows(self.cues)
        self.write_rows(self.cues, sample[:-1])  # This cue has no translation to catch the deletion first.
        args = ("--out", self.temp / "dist", "--revision", "test", "--catalog-base", "HEAD")
        self.assertIn("without a retirement record", self.cli("build_pack", *args, ok=False).stderr)
        self.write_rows(self.cues, sample[1:])
        path = self.cues.with_name("unit.json")
        unit = json.loads(path.read_text())
        unit["retired_ids"].append(sample[0]["cue_id"])
        path.write_text(json.dumps(unit) + "\n", encoding="utf-8")
        self.cli("build_pack", *args)
        self.edit_row(self.cues, 0, source_text="This changes meaning.")
        self.assertIn("without a source_rev increment", self.cli("build_pack", *args, ok=False).stderr)
        self.edit_row(self.cues, 0, source_rev=2)
        self.cli("build_pack", *args)
        self.git("add", ".")
        self.git("commit", "-qm", "accept revision and retirement")
        self.edit_row(self.cues, 0, source_rev=1)
        self.assertIn("source_rev decreased", self.cli("build_pack", *args, ok=False).stderr)
        unit["retired_ids"] = []
        path.write_text(json.dumps(unit) + "\n", encoding="utf-8")
        # Reintroducing the retired cue with its original ID cannot be legalized by deleting the tombstone.
        sample[1]["source_rev"], sample[1]["source_text"] = 2, "This changes meaning."
        self.write_rows(self.cues, sample)
        self.assertIn("retirement record removed", self.cli("build_pack", *args, ok=False).stderr)

    def test_direct_canonical_edits_do_not_reapprove_stale_text(self):
        self.start_history()
        self.edit_row(self.translations, 0, text="Texto revisado.")
        args = ("--out", self.temp / "dist", "--revision", "test", "--catalog-base", "HEAD")
        self.cli("build_pack", *args)
        self.edit_row(self.translations, 2, text="Edición con la revisión incorrecta.")
        self.assertIn("edited translation requires the current source_rev",
                      self.cli("build_pack", *args, ok=False).stderr)
        self.edit_row(self.translations, 2, source_rev=2)
        self.cli("build_pack", *args)

    def test_revisionless_srt_and_old_edited_tsv_are_rejected(self):
        path = self.temp / "old.tsv"
        cue = self.read_rows(self.cues)[2]
        self.assertEqual(cue["source_rev"], 2)
        path.write_text(f"cue_id\ttranslation\tsource_rev\n{cue['cue_id']}\tEdited\t1\n")
        args = ("--unit", UNIT, "--locale", LOCALE)
        self.assertIn("source_rev changed", self.cli("import_sheet", *args, "--in", path, ok=False).stderr)
        path = self.temp / "old.srt"
        path.write_text(f"1\n00:00:01,000 --> 00:00:02,000\n[{cue['cue_id']}]\nEdited\n")
        self.assertIn("source_rev changed", self.cli("import_sheet", *args, "--in", path, ok=False).stderr)

    @staticmethod
    def read_rows(path):
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    @staticmethod
    def write_rows(path, rows):
        path.write_text("".join(json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n"
                                for line in rows), encoding="utf-8")

    def edit_row(self, file, index, **fields):
        rows = self.read_rows(file)
        rows[index].update(fields)
        self.write_rows(file, rows)

    def assert_validation_error(self, expected):
        report = json.loads(self.cli("validate", "--json", ok=False).stdout)
        self.assertGreater(report["errors"], 0)
        self.assertTrue(any(expected in item["message"] and item["severity"] == "error"
                            for item in report["issues"]), report)

    def test_fixture_and_strict_warnings(self):
        report = json.loads(self.cli("validate", "--json").stdout)
        self.assertEqual((report["errors"], report["warnings"]), (0, 1))
        self.assertIn("demo_radio_01_c003: outdated", report["issues"][0]["message"])
        self.assertIn("outdated", self.cli("validate", "--strict-warnings", ok=False).stdout)

    def test_cps_warning_uses_root_registry(self):
        config = self.root / "config"
        config.mkdir()
        (config / "locales.json").write_text(json.dumps({
            "schema_version": 1, "locales": {LOCALE: {"native_name": "Español", "cps_warn": 5}},
        }), encoding="utf-8")
        self.assertIn("CPS exceeds 5", self.cli("validate").stdout)

    def test_duplicate_id(self):
        self.edit_row(self.cues, 1, cue_id="demo_radio_01_c001")
        self.assert_validation_error("duplicate cue_id")

    def test_reused_retired_id(self):
        self.edit_row(self.cues, 0, cue_id="demo_radio_01_c000")
        self.assert_validation_error("reused retired cue_id")

    def test_bad_timing(self):
        for changes in ({"start_ms": -1}, {"end_ms": 12001}, {"end_ms": 0}, {"start_ms": True}):
            with self.subTest(changes=changes):
                shutil.copyfile(REPO / "examples" / self.cues.relative_to(self.root), self.cues)
                self.edit_row(self.cues, 0, **changes)
                self.assert_validation_error("expected int" if changes == {"start_ms": True} else "invalid timing")

    def test_unsorted_cues(self):
        first, second, *rest = self.read_rows(self.cues)
        self.write_rows(self.cues, [second, first, *rest])
        self.assert_validation_error("unsorted cues")

    def test_missing_track(self):
        self.edit_row(self.cues, 0, audio_id="missing")
        self.assert_validation_error("missing from resource tracks")

    def test_track_shards_and_instrumental_database_without_srt(self):
        resource_file = self.root / "catalog/radio/resource.json"
        resource = json.loads(resource_file.read_text())
        folder = resource_file.parent / "tracks"
        folder.mkdir()
        tracks = resource["tracks"]
        (folder / "demo.json").write_text(json.dumps(tracks), encoding="utf-8")
        resource.update(tracks={}, track_shards=["demo.json"])
        resource_file.write_text(json.dumps(resource), encoding="utf-8")
        self.edit_row(self.cues, 0, source_text="", flags=["instrumental"])
        out = self.temp / "packs"
        self.cli("build_pack", "--out", out, "--revision", "instrumental", "--skip-srt")
        self.cli("verify_pack", out, root=False)
        self.assertFalse(list(out.glob("srt.*")))
        with closing(sqlite3.connect(out / "subtitles.radio.es-419.sqlite")) as db:
            self.assertEqual(db.execute("SELECT src,zh FROM subtitle_cue ORDER BY a").fetchone(),
                             ("", self.read_rows(self.translations)[0]["text"]))
        resource["tracks"] = tracks
        resource_file.write_text(json.dumps(resource), encoding="utf-8")
        self.assert_validation_error("duplicate audio_id across track shards")

    def test_unknown_translation_cue(self):
        self.edit_row(self.translations, 0, cue_id="in_another_episode")
        self.assert_validation_error("unknown cue_id")

    def test_future_translation_revision(self):
        self.edit_row(self.translations, 0, source_rev=2)
        self.assert_validation_error("source_rev exceeds catalog")

    def test_empty_approved_text(self):
        self.edit_row(self.translations, 0, text=" \n ")
        self.assert_validation_error("text: must not be empty")

    def test_invalid_status(self):
        self.edit_row(self.translations, 0, status="outdated")
        self.assert_validation_error("invalid status")

    def test_control_character(self):
        self.edit_row(self.translations, 0, text="x\0y")
        self.assert_validation_error("disallowed control characters")

    def test_invalid_locale(self):
        (self.root / "l10n" / LOCALE).rename(self.root / "l10n" / "es_419")
        self.assert_validation_error("invalid BCP-47")

    def test_wrong_source_language(self):
        self.edit_row(self.cues, 0, source_language="en/US")
        self.assert_validation_error("invalid BCP-47")

    def test_invalid_jsonl(self):
        with self.cues.open("a", encoding="utf-8") as handle:
            handle.write('{"cue_id":\n')
        self.assert_validation_error("Expecting value")

    def test_invalid_glossary(self):
        folder = self.root / "glossary"
        folder.mkdir()
        glossary = folder / (LOCALE + ".csv")
        glossary.write_text("source,target,context,note,status\n", encoding="utf-8")
        self.assert_validation_error("invalid glossary CSV header")
        glossary.write_text("source,target,context,status,note\nnight shift,turno nocturno,,draft,\n",
                            encoding="utf-8")
        self.assert_validation_error("invalid glossary status")

    def test_tsv_round_trip(self):
        path = self.temp / "sheet.tsv"
        self.cli("export_sheet", "--unit", UNIT, "--locale", LOCALE, "--format", "tsv", "--out", path)
        original = self.translations.read_bytes()
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle, dialect="excel-tab")
            header = reader.fieldnames
            rows = list(reader)
        self.assertEqual(header, ["cue_id", "timing", "duration_s", "speaker", "context",
                                  "source_text", "translation", "status", "source_rev"])
        self.assertEqual([row["status"] for row in rows], ["approved", "draft", "outdated", "untranslated"])
        self.assertEqual(rows[0]["timing"], "00:00:00,000 --> 00:00:02,400")
        self.assertEqual(rows[0]["duration_s"], "2.400")
        self.cli("import_sheet", "--unit", UNIT, "--locale", LOCALE, "--in", path)
        self.assertEqual(self.translations.read_bytes(), original)

        rows[1]["translation"] = ""  # an empty cell does not delete an existing translation
        rows[2]["translation"] = "Llamaré al llegar."
        rows[2]["source_rev"] = "2"
        rows[3]["translation"] = "Cuídate.\nBuen viaje."
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, header, dialect="excel-tab", lineterminator="\r\n")
            writer.writeheader()
            writer.writerows(reversed(rows))  # catalog ordering is restored on import
        self.cli("import_sheet", "--unit", UNIT, "--locale", LOCALE, "--in", path)
        result = self.read_rows(self.translations)
        self.assertEqual([row["cue_id"] for row in result], [row["cue_id"] for row in rows])
        self.assertEqual([row["status"] for row in result], ["approved", "draft", "draft", "draft"])
        self.assertEqual(result[1]["text"], "Llámanos cuando vuelvan a abrir el puente.")
        self.assertEqual(result[2]["source_rev"], 2)
        self.assertEqual(result[3]["text"], rows[3]["translation"])
        self.assertNotIn(b"\r", self.translations.read_bytes())
        self.cli("validate", "--strict-warnings")
        self.cli("import_sheet", "--unit", UNIT, "--locale", LOCALE, "--in", path, "--status", "approved")
        self.assertEqual(self.read_rows(self.translations)[3]["status"], "approved")

    def test_srt_round_trip_and_skip_blank_blocks(self):
        path = self.temp / "sheet.srt"
        self.edit_row(self.translations, 0, text="Primera línea.\nSegunda línea.")
        self.cli("export_sheet", "--unit", UNIT, "--locale", LOCALE, "--format", "srt", "--out", path)
        original = self.translations.read_bytes()
        contents = path.read_text(encoding="utf-8")
        self.assertIn("00:00:05,200 --> 00:00:07,900\n[demo_radio_01_c003 rev=1]", contents)
        self.cli("import_sheet", "--unit", UNIT, "--locale", LOCALE, "--in", path)
        self.assertEqual(self.translations.read_bytes(), original)
        blocks = contents.strip().split("\n\n")
        blocks = [blocks[0], blocks[3] + "\nBuen viaje."]
        path.write_bytes(("\ufeff" + "\n".join(blocks)).replace("\n", "\r\n").encode("utf-8"))
        self.cli("import_sheet", "--unit", UNIT, "--locale", LOCALE, "--in", path)
        rows = self.read_rows(self.translations)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["status"], "approved")
        self.assertEqual(rows[2]["source_rev"], 1)
        self.assertEqual(rows[3], {"cue_id": "demo_radio_01_c004", "source_rev": 1,
                                   "text": "Buen viaje.", "status": "draft"})

    def test_downloaded_translation_kit_round_trips_through_tsv_import(self):
        self.edit_row(self.cues, 3, source_text="=Broken radio display")
        out = self.temp / "kits"
        self.cli("export_translation_kits", "--out", out)
        with ZipFile(out / "translation-kit.radio.zip") as archive:
            index = list(csv.DictReader(archive.read("INDEX.tsv").decode("utf-8-sig").splitlines(),
                                        dialect="excel-tab"))
            self.assertEqual([item["unit_id"] for item in index], [UNIT])
            self.assertEqual(index[0]["subtitle_rows"], "4")
            path = self.temp / "returned.tsv"
            path.write_bytes(archive.read(index[0]["sheet"]))
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, dialect="excel-tab")
            fields = reader.fieldnames
            rows = list(reader)
        self.assertTrue(all(row["translation"] == "" for row in rows))
        self.assertEqual(rows[3]["source_text"], "'=Broken radio display")
        rows[3]["translation"] = "Pantalla de radio averiada."
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fields, dialect="excel-tab")
            writer.writeheader()
            writer.writerows(rows)
        self.cli("import_sheet", "--unit", UNIT, "--locale", LOCALE, "--in", path)
        self.assertEqual(self.read_rows(self.translations)[3], {
            "cue_id": "demo_radio_01_c004", "source_rev": 1,
            "text": "Pantalla de radio averiada.", "status": "draft",
        })

    def test_uploaded_worksheet_rebuilds_preview_and_approved_database(self):
        path = self.root / "submissions" / "fr" / "episode-01.tsv"
        path.parent.mkdir(parents=True)
        path.write_text("unit_id\tcue_id\tsource_rev\tentry_mode\ttranslation\n"
                        f"{UNIT}\tdemo_radio_01_c001\t1\ttranslate\tOn passe en direct.\n",
                        encoding="utf-8")
        for submitted, tier, suffix in (("draft", "community", ".community"), ("approved", "approved", "")):
            out = self.temp / tier
            self.cli("build_pack", "--out", out, "--revision", "upload", "--tier", tier,
                     "--submissions", submitted, "--translated-resources-only", "--skip-srt")
            with closing(sqlite3.connect(out / f"subtitles.radio.fr{suffix}.sqlite")) as db:
                self.assertEqual(db.execute("SELECT zh FROM subtitle_cue ORDER BY a").fetchone(), ("On passe en direct.",))
            self.cli("verify_pack", out, root=False)
        self.assertFalse((self.root / "l10n" / "fr").exists())
        path.write_text(path.read_text().replace("\t1\ttranslate", "\t2\ttranslate"), encoding="utf-8")
        out = self.temp / "invalid"
        err = self.cli("build_pack", "--out", out, "--revision", "upload", "--submissions", "draft", ok=False)
        self.assertIn("source_rev changed", err.stderr)
        self.assertFalse(out.exists())

    def test_import_rejects_unmapped_srt_before_writing(self):
        path = self.temp / "sheet.srt"
        path.write_text("1\n00:00:00,000 --> 00:00:02,000\nTítular sin identificador.\n",
                        encoding="utf-8")
        original = self.translations.read_bytes()
        response = self.cli("import_sheet", "--unit", UNIT, "--locale", LOCALE, "--in", path, ok=False)
        self.assertIn("expected [cue_id]", response.stderr)
        self.assertEqual(self.translations.read_bytes(), original)

    def test_build_both_tiers(self):
        out = self.temp / "packs"
        self.cli("build_pack", "--out", out, "--revision", "0.1.0-demo",
                 "--tier", "both", "--release-tag", "v0.1.0-demo")
        index = json.loads((out / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(set(index), {"schema_version", "generated_at", "repository", "release_tag", "packs"})
        self.assertEqual(index["schema_version"], 1)
        datetime.strptime(index["generated_at"], "%Y-%m-%dT%H:%M:%SZ")
        self.assertEqual(index["repository"], "liusihang/GTAVI-LocalizationPlus-Translations")
        self.assertEqual(index["release_tag"], "v0.1.0-demo")
        self.assertEqual([pack["tier"] for pack in index["packs"]], ["approved", "community"])
        source = self.read_rows(self.cues)
        l10n = self.read_rows(self.translations)
        for pack in index["packs"]:
            tier = pack["tier"]
            with self.subTest(tier=tier):
                suffix = ".community" if tier == "community" else ""
                sqlite = out / f"subtitles.radio.es-419{suffix}.sqlite"
                bundle = out / f"pack.es-419{suffix}.zip"
                srt = out / f"srt.radio.es-419{suffix}.zip"
                with closing(sqlite3.connect(sqlite)) as db:
                    meta = dict(db.execute("SELECT key, value FROM meta"))
                    self.assertEqual(meta.pop("subtitle_db_format"), "1")
                    self.assertRegex(meta.pop("structure_sha256"), r"^[a-f0-9]{64}$")
                    self.assertEqual(meta, {
                        "resource_id": "radio", "audio_revision": "demo-audio-rev-v1",
                        "subtitle_revision": "0.1.0-demo", "language": LOCALE,
                        "pack_tier": tier, "schema_version": "1",
                    })
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                    self.assertEqual([row[2] for row in db.execute("PRAGMA index_info(cue_time)")],
                                     ["audio_id", "a"])
                    translated = [l10n[0]["text"], l10n[1]["text"] if tier == "community" else "", "", ""]
                    self.assertEqual(db.execute("SELECT * FROM subtitle_cue ORDER BY a").fetchall(), [
                        (row["audio_id"], row["start_ms"] / 1000, row["end_ms"] / 1000,
                         row["source_text"], text, row["speaker"], row["cue_id"], row["source_rev"]) for row, text in zip(source, translated)
                    ])
                with ZipFile(bundle) as archive:
                    self.assertEqual(set(archive.namelist()), {"es-419/radio.sqlite", "es-419/pack.json"})
                    self.assertEqual(archive.read("es-419/radio.sqlite"), sqlite.read_bytes())
                    self.assertEqual(json.loads(archive.read("es-419/pack.json")), {
                        "schema_version": 1, "locale": LOCALE, "native_name": "Español (Latinoamérica)",
                        "pack_tier": tier, "subtitle_revision": "0.1.0-demo",
                    })
                with ZipFile(srt) as archive:
                    self.assertEqual(archive.namelist(), [UNIT + ".srt"])
                    captions = archive.read(UNIT + ".srt").decode("utf-8")
                    self.assertNotIn("[demo_radio_01_", captions)
                    for row, text in zip(source, translated):
                        self.assertIn(text or row["source_text"], captions)
                    self.assertNotIn(l10n[2]["text"], captions)
                self.assertEqual(pack["coverage"], {
                    "approved": 1, "draft": 1, "outdated": 1, "untranslated": 1, "total": 4,
                })
                for label, file in (("sqlite", sqlite), ("bundle_zip", bundle), ("srt_zip", srt)):
                    self.assertEqual(pack[label], {
                        "filename": file.name, "bytes": file.stat().st_size,
                        "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                        "url": "https://github.com/liusihang/GTAVI-LocalizationPlus-Translations/"
                               "releases/download/v0.1.0-demo/" + file.name,
                    })
        checksum_file = out / "SHA256SUMS.txt"
        entries = [line.split("  ", 1) for line in checksum_file.read_text(encoding="utf-8").splitlines()]
        self.assertEqual({name for _, name in entries}, {file.name for file in out.iterdir()} - {checksum_file.name})
        for digest, name in entries:
            self.assertEqual(digest, hashlib.sha256((out / name).read_bytes()).hexdigest())
        self.cli("verify_pack", out, root=False)
        (out / "index.json").write_text("{}", encoding="utf-8")
        self.assertIn("SHA-256 mismatch", self.cli("verify_pack", out, root=False, ok=False).stderr)

    def test_release_bundle_only(self):
        out = self.temp / "release"
        self.cli("build_pack", "--out", out, "--revision", "1.0.0",
                 "--release-tag", "v1.0.0", "--bundle-only")
        self.assertEqual({p.name for p in out.iterdir()},
                         {"pack.es-419.zip", "index.json", "SHA256SUMS.txt"})
        [pack] = json.loads((out / "index.json").read_text(encoding="utf-8"))["packs"]
        self.assertIsNone(pack["sqlite"])
        self.assertIsNone(pack["srt_zip"])
        with ZipFile(out / "pack.es-419.zip") as archive:
            self.assertEqual(set(archive.namelist()), {"es-419/pack.json", "es-419/radio.sqlite"})
        self.cli("verify_pack", out, root=False)

    def test_update_catalog_only_advertises_approved_packs(self):
        for tier in ("approved", "community"):
            out = self.temp / tier
            self.cli("build_pack", "--out", out, "--revision", "settings", "--updates",
                     "--bundle-only", "--tier", tier)
            self.cli("verify_pack", out, root=False)
            index_path = out / "index.json"
            index = json.loads(index_path.read_text())
            self.assertEqual(index["locales"],
                             {LOCALE: "Español (Latinoamérica)"} if tier == "approved" else {})
            index["locales"]["fr"] = "Français"
            index_path.write_text(json.dumps(index))
            sums = out / "SHA256SUMS.txt"
            manifest = sums.read_text()
            old = next(line for line in manifest.splitlines() if line.endswith("  index.json"))
            sums.write_text(manifest.replace(old, hashlib.sha256(index_path.read_bytes()).hexdigest()
                                             + "  index.json"))
            self.assertIn("published languages do not match",
                          self.cli("verify_pack", out, root=False, ok=False).stderr)

    def test_builder_rejects_invalid_dataset(self):
        self.edit_row(self.translations, 0, text="")
        out = self.temp / "packs"
        self.assertIn("validation failed", self.cli("build_pack", "--out", out, "--revision", "invalid",
                                                    ok=False).stderr)
        self.assertFalse(out.exists())

    def test_bundle_includes_each_resource_and_preserves_npc_tables(self):
        radio = self.root / "catalog" / "radio"
        npc = radio.with_name("npc")
        shutil.copytree(radio, npc)
        for filename in ("resource.json", "original-demo/episode-01/unit.json",
                         "original-demo/episode-01/cues.jsonl"):
            path = npc / filename
            path.write_text(path.read_text(encoding="utf-8").replace("radio", "npc"), encoding="utf-8")
        assets = self.temp / "aux"
        assets.mkdir()
        with closing(sqlite3.connect(assets / "npc.sqlite")) as db:
            db.executescript("""
                CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
                INSERT INTO meta VALUES ('resource_id', 'npc'), ('audio_revision', 'demo-audio-rev-v1');
                CREATE TABLE npc_group(id INTEGER PRIMARY KEY, label TEXT);
                CREATE INDEX npc_group_label ON npc_group(label);
                INSERT INTO npc_group VALUES (1, 'Fictional character');
                CREATE TABLE npc_group_member(group_id INTEGER, audio_id TEXT);
                INSERT INTO npc_group_member VALUES (1, 'fictional_demo_npc_01');
                CREATE TABLE npc_cue_origin(n INTEGER PRIMARY KEY, note TEXT);
                INSERT INTO npc_cue_origin VALUES (1, 'original group cue');
                CREATE TABLE unrelated(private TEXT);
            """)
        out = self.temp / "packs"
        args = ("--out", out, "--revision", "aux-test")
        self.assertIn("pack-inputs/npc.sqlite.gz", self.cli("build_pack", *args, ok=False).stderr)
        portable_inputs = self.root / "pack-inputs"
        portable_inputs.mkdir()
        (portable_inputs / "npc.sqlite.gz").write_bytes(gzip.compress((assets / "npc.sqlite").read_bytes()))
        self.cli("build_pack", *args, "--base-url", "https://example.test/packs/")
        with closing(sqlite3.connect(out / "subtitles.npc.es-419.sqlite")) as db:
            self.assertEqual(db.execute("SELECT * FROM npc_group").fetchall(), [(1, "Fictional character")])
            self.assertEqual(db.execute("SELECT * FROM npc_group_member").fetchall(),
                             [(1, "fictional_demo_npc_01")])
            self.assertEqual(db.execute("SELECT * FROM npc_cue_origin").fetchall(), [(1, "original group cue")])
            self.assertEqual(db.execute("PRAGMA index_info(npc_group_label)").fetchone()[2], "label")
            self.assertIsNone(db.execute("SELECT name FROM sqlite_schema WHERE name='unrelated'").fetchone())
            self.assertEqual(db.execute("SELECT DISTINCT zh FROM subtitle_cue").fetchall(), [("",)])
        with ZipFile(out / "pack.es-419.zip") as archive:
            self.assertEqual(set(archive.namelist()),
                             {"es-419/radio.sqlite", "es-419/npc.sqlite", "es-419/pack.json"})
        packs = json.loads((out / "index.json").read_text(encoding="utf-8"))["packs"]
        self.assertEqual({row["resource_id"] for row in packs}, {"npc", "radio"})
        self.assertEqual({row["bundle_zip"]["url"] for row in packs},
                         {"https://example.test/packs/pack.es-419.zip"})
        self.cli("verify_pack", out, root=False)


if __name__ == "__main__":
    unittest.main()
