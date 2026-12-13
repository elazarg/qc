import isolated  # noqa: F401
import hidden_tk  # noqa: F401

from copy import deepcopy
from dataclasses import replace
import json
from unittest.mock import patch

from qc_mcp import leveling

from lab.qc import discovery, versions
from lab.qc.sim import MY_PRESETS
from lab.sound import catalog
from lab.sound.chain import Block, Chain
from support import EngineCase, HIWATT, PLEXI, V30, one_row


class PresetVersionsTest(EngineCase):
    def setUp(self):
        super().setUp()
        self.addCleanup(self.engine.close)
        self.folder = self.slots.folder
        self.archive = self.folder / "preset-versions"
        self.slot = {"folder_key": MY_PRESETS, "position": 5}

    def test_reading_a_changed_slot_keeps_both_sounds_and_repeating_the_read_keeps_one_copy(self):
        self.engine.read(self.slot)
        self.engine.read(self.slot)
        self.device.save_slot(MY_PRESETS, 5, "Mine", [(HIWATT, {}), (V30, {})])
        self.engine.read(self.slot)
        records = versions.listed(self.folder)
        self.assertEqual(len(records), 2)
        self.assertEqual({record["kind"] for record in records}, {"read"})
        sounds = [versions.sound(self.folder, record["key"]) for record in records]
        self.assertEqual({sound.chain.block(0, 0).model for sound in sounds}, {PLEXI, HIWATT})
        self.assertNotEqual(sounds[0].id, sounds[1].id)
        self.assertTrue(all(sound.saved is None for sound in sounds))

    def test_a_verified_save_archives_the_actual_playable_readback_and_ignores_cache_saves(self):
        chain = one_row(PLEXI, V30)
        self.engine.rig.ready(chain)
        self.assertEqual(versions.listed(self.folder), [])
        slot, saved = self.engine.save(chain, "Encore")
        record, = versions.listed(self.folder)
        self.assertEqual((record["name"], record["kind"], record["slot"]), ("Encore", "save", slot))
        self.assertEqual(versions.sound(self.folder, record["key"]).chain, saved)
        self.assertEqual(Chain.from_record(record["chain"]), saved)
        self.assertEqual(record["firmware"], self.unit.firmware)

    def test_a_failed_local_copy_does_not_retry_or_hide_a_confirmed_hardware_write(self):
        with patch.object(versions, "write_whole", side_effect=OSError("disk full")):
            self.engine.save(one_row(HIWATT), "Outro")
        self.assertEqual(sum(name == "save" for name, _ in self.device.log), 1)
        self.assertIn("disk full", (self.folder / "errors.log").read_text(encoding="utf-8"))

    def test_inspecting_a_file_is_read_only_and_keeping_it_preserves_unknown_bytes_and_marks_omissions(self):
        preset = deepcopy(self.device.working)
        preset.midi_messages.add(type=1)
        preset.default_scene = 3
        data = preset.SerializeToString() + bytes((0xf0, 0x7f, 1))
        source = self.folder / "incoming.pb"
        source.write_bytes(data)
        discovery.preset_file(source, "4.1")
        self.assertFalse(self.archive.exists())
        key = discovery.preset_file(source, "4.1", keep_grid=self.folder)["version"]
        record, = versions.listed(self.folder)
        self.assertEqual((self.archive / (key + ".pb")).read_bytes(), data)
        self.assertIn("unknown fields", record["omitted"])
        self.assertIn("MIDI", record["omitted"])
        self.assertIn("preset defaults", record["omitted"])
        self.assertFalse(versions.sound(self.folder, key).saved)

    def test_a_damaged_source_cannot_be_auditioned_or_written_over_and_the_other_version_stays_available(self):
        preset = self.device.working
        key = versions.keep(self.folder, preset, kind="import")
        source = self.archive / (key + ".pb")
        source.write_bytes(b"broken")
        with self.assertRaises(ValueError):
            versions.sound(self.folder, key)
        with self.assertRaises(ValueError):
            versions.keep(self.folder, preset, kind="import")
        self.assertEqual(source.read_bytes(), b"broken")
        self.engine.read(self.slot)
        self.assertEqual(len(versions.listed(self.folder)), 2)
        source.with_suffix(".json").write_text("{", encoding="utf-8")
        other, = versions.listed(self.folder)
        self.assertNotEqual(key, other["key"])
        self.assertEqual(versions.sound(self.folder, other["key"]).name, "Mine")

    def test_a_malformed_version_index_is_skipped_and_never_replaced_on_another_read(self):
        preset = self.device.working
        key = versions.keep(self.folder, preset, kind="import")
        index = self.archive / (key + ".json")
        record, = versions.listed(self.folder)
        for invalid in ({"kind": None}, {"dependencies": [42]}, {"omitted": [{}]}, {"at": "bad date"}):
            with self.subTest(invalid=invalid):
                data = json.dumps({**record, **invalid})
                index.write_text(data, encoding="utf-8")
                self.assertEqual(versions.listed(self.folder), [])
                with self.assertRaises(ValueError):
                    versions.keep(self.folder, preset, kind="import")
                self.assertEqual(index.read_text(encoding="utf-8"), data)

    def test_an_external_ir_must_be_in_the_local_inventory_before_a_version_can_be_auditioned(self):
        preset = deepcopy(self.device.working)
        selector = preset.chains[0].models[1].params[1]
        for item in selector.param_values:
            item.string_value = "CIR_abcd"
        key = versions.keep(self.folder, preset, kind="import")
        record, = versions.listed(self.folder)
        self.assertEqual(record["dependencies"][0]["key"], "CIR_abcd")
        with self.assertRaisesRegex(ValueError, "refresh the library"):
            versions.sound(self.folder, key)

    def test_a_single_scene_change_names_the_part_and_uses_the_fader_scale(self):
        zero, boost = leveling.norm_of(0), leveling.norm_of(2)
        base = one_row(PLEXI, V30, output={catalog.LANE_VOLUME: zero}).name_scene(1, "Solo")
        after = base.with_row(0, replace(base.rows[0], output={catalog.LANE_VOLUME: (zero, boost) + (zero,) * 6}))
        lines = versions.changes(base, after)
        self.assertTrue(any("Solo" in line and "+2.0 dB" in line for line in lines), lines)
        self.assertEqual(versions.changes(base, base), [])
        cab = Block(V30).set(1, ("CIR_aa", "CIR_bb") + ("CIR_aa",) * 6)
        lines = versions.changes(base.with_block(0, 1, Block(V30).set(1, "CIR_aa")), base.with_block(0, 1, cab))
        self.assertTrue(any("Solo" in line and "CIR_bb" in line for line in lines), lines)
