"""Setup and sound check: the stage EQ check, the take check, and asking the simulated unit.

Ported from test_stage_check."""

import sys as _sys, pathlib as _pathlib; _sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import isolated  # noqa: E402,F401  (a data folder of its own; no way to the real unit, driver or Codex)
import hidden_tk  # noqa: E402,F401  (keeps every window off the screen)

from dataclasses import replace
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from qc_mcp import protocol

from lab.hearing.audio import RATE, read_wave
from lab.hearing.measure import measure
from lab.qc import assets, rehearsal
from lab.sound.chain import Chain, Row
from lab.sound.sounds import Sound
from lab.tools import soundcheck

sys.path.insert(0, str(Path(__file__).resolve().parent))
from support import EngineCase, PLEXI, StudioCase, V30, chain, host, phrase  # noqa: E402


class StageCheckTest(unittest.TestCase):
    def wet(self):
        t = np.arange(RATE, dtype=float) / RATE
        a = .09 * np.sin(2 * np.pi * 45 * t) + .08 * np.sin(2 * np.pi * 580 * t)
        b = .09 * np.sin(2 * np.pi * 6100 * t)
        return np.column_stack((a + b, a - b)).astype(np.float32)

    def test_two_distinct_eq_moves_are_level_matched_and_the_source_is_kept(self):
        wet = self.wet()
        original = wet.copy()
        variants = soundcheck.stage_variants(wet, "mix")
        np.testing.assert_array_equal(wet, original)
        (_, plain), (low, low_audio), (high, high_audio) = variants
        self.assertEqual(low["post_eq"][0]["type"], "high_pass")
        self.assertEqual(high["post_eq"][0]["type"], "high_shelf")
        self.assertLess(measure(low_audio).rms_db, measure(high_audio).rms_db)
        with TemporaryDirectory() as folder:
            # The stage versions are a blind comparison like any other: the workbench's, kept with the others.
            from lab.tools import workbench

            target, record = soundcheck.stage_comparison(Path(folder), wet, "mix", seed=1)
            self.assertEqual(target.parent, Path(folder) / "comparisons")
            self.assertEqual(json.loads((target / "comparison.json").read_text(encoding="utf-8")), record)
            self.assertEqual((record["kind"], record["about"]["context"]), ("Stage EQ", "mix"))
            self.assertEqual(set(record["auditions"]), set("ABC"))
            self.assertEqual({row["name"] for row in record["auditions"].values()},
                             {"As it is", "Low-end cleanup", "Gentler top"})
            cut = next(row for row in record["auditions"].values() if row["name"] == "Low-end cleanup")
            self.assertEqual(cut["post_eq"][0]["type"], "high_pass")
            auditions = workbench.auditions(target, record)
            loudness = [measure(audio).lufs for audio in auditions.values()]
            self.assertLess(max(loudness) - min(loudness), .05)
            self.assertEqual(read_wave(target / "audition-A.wav").shape[1], 2)
            self.assertEqual([path for path, _ in workbench.earlier(folder)], [target])
            for name in ("level_matched", "blind", "keep_preview"):     # the sound check's own copy is gone
                self.assertFalse(hasattr(soundcheck, name), name)

    def test_a_clipped_or_silent_sound_is_refused(self):
        for value in (0., 1.):
            with self.assertRaisesRegex(ValueError, "unclipped"):
                soundcheck.stage_variants(np.full((RATE, 1), value, dtype=np.float32))
        with self.assertRaises(ValueError):
            soundcheck.stage_variants(self.wet(), "arena")

    def test_the_shelf_cuts_the_top_and_leaves_the_bottom(self):
        from scipy import signal

        b, a = soundcheck.high_shelf(4000, -6.)
        _, response = signal.freqz(b, a, worN=[100, 15000], fs=RATE)
        self.assertAlmostEqual(20 * np.log10(abs(response[0])), 0., delta=.1)
        self.assertAlmostEqual(20 * np.log10(abs(response[1])), -6., delta=.5)

    def test_the_take_check_warns_of_a_hot_input(self):
        report = soundcheck.take_report(phrase(level=.8))
        self.assertTrue(any("reducing the Quad Cortex input gain" in check and "headroom" in check
                            for check in report["checks"]))
        quiet = soundcheck.take_report(phrase(level=.05))
        self.assertEqual(quiet["checks"], [])
        self.assertGreater(quiet["headroom_db"], 20)
        self.assertTrue(any("try +6 dB" in check for check in
                            soundcheck.take_report(phrase(level=.05), input_calibration=True)["checks"]))

    def test_the_take_is_measured_the_one_way_the_app_measures(self):
        dry = phrase(level=.2)
        wide = np.column_stack((dry[:, 0], -dry[:, 0]))             # out of phase: nothing left in mono
        report = soundcheck.take_report(dry, wide)
        self.assertEqual(report["dry"], measure(dry).to_record())
        self.assertLess(report["wet"]["mono_fold_down_db"], -60)
        self.assertIsNone(soundcheck.mono_fold_down_db(dry))
        self.assertAlmostEqual(soundcheck.mono_fold_down_db(np.column_stack((dry[:, 0], dry[:, 0]))), 0., places=3)


class IdleCheckTest(unittest.TestCase):
    def test_the_gate_is_kept_only_when_it_lowers_idle_noise_and_leaves_soft_playing(self):
        idle = phrase(seconds=2.5, level=.002)
        dry = phrase(seconds=2., level=.2)
        tone = chain(PLEXI, V30)
        input_end = len(idle) + 2 * RATE

        def rendered(engine, chain, probe, **options):
            wet = np.pad(probe * 4., ((0, RATE), (0, 0)))
            if chain.block(0, 0).model == soundcheck.UTILITY_GATE:
                wet[:input_end] *= .1
                if cut_notes:
                    wet[input_end:] *= .1
            return wet

        with patch.object(soundcheck, "render", rendered):
            cut_notes = False
            found = soundcheck.idle_check(None, tone, {}, idle, dry, 0)
            self.assertEqual(found["reduction_db"], 20.)
            self.assertEqual(found["chain"].block(0, 1), tone.block(0, 0))
            cut_notes = True
            self.assertIsNone(soundcheck.idle_check(None, tone, {}, idle, dry, 0)["chain"])

    def test_a_guitar_gate_is_not_offered_for_noise_present_with_zero_input(self):
        idle = phrase(seconds=3., level=.001)
        with patch.object(soundcheck, "render", side_effect=lambda engine, chain, dry, **options: np.full_like(dry, .01)):
            found = soundcheck.idle_check(None, chain(PLEXI, V30), {}, idle, None, 0)
        self.assertIsNone(found["chain"])
        self.assertIn("silent input", found["note"])


class OnTheUnitTest(unittest.TestCase):
    def test_the_dry_input_is_recorded_and_played_through_the_sound(self):
        with TemporaryDirectory() as folder:
            unit = host(folder)
            try:
                report = unit.call("lab.tools.soundcheck.check", chain(PLEXI, V30), None, 1.).result(60)
                self.assertIn("wet", report)
                self.assertLess(report["dry"]["peak_db"], 0)
                self.assertIsNotNone(report["wet"]["lufs"])
                found = unit.call("lab.tools.probe.unit_state").result(30)
                self.assertEqual(found["firmware"], "4.1.1")
                self.assertTrue(found["tone_lab"])
                self.assertTrue(found["calibrated"])      # the check measured the round trip first
                wet = unit.call("lab.tools.soundcheck.stage_render", chain(PLEXI, V30), phrase()).result(60)
                self.assertEqual(len(soundcheck.stage_variants(wet, "frfr")), 3)
            finally:
                unit.close()


class RehearsalTest(EngineCase):
    def test_the_setup_reports_the_cab_bypass_change_on_the_rows_and_scenes_that_use_it(self):
        cab = chain(V30).block(0, 0)
        first = chain(V30)
        third = Chain((Row(), Row(), replace(first.rows[0], cells=(replace(cab, bypass=(False, True)
                                                                           + (False,) * 6),))),
                      ("Verse", "Solo"))
        ir = assets.Asset("ir", "CIR_abcd", "Cab IR")
        loader = third.with_block(2, 0, assets.block_for(ir))
        songs = [("One", first, None), ("Three", third, None), ("Loader", loader, None)]
        general = protocol.message_class("GeneralSettings", "4.1")()
        general.global_bypass_cab.SetInParent()
        original_read = self.device.read_state

        def read(name, **kwargs):
            return general if name == "GeneralSettings" else original_read(name, **kwargs)

        with patch.object(self.device, "read_state", side_effect=read), patch.object(
                self.device, "list_directory", wraps=self.device.list_directory) as listing:
            before = rehearsal.observe(self.engine, songs)
            self.assertEqual(listing.call_count, 1)
            self.assertFalse(before["accepted"])
            self.assertEqual(before["setup"]["global_bypass_cab"], [False] * 4)
            self.assertIn("global_bypass_ir", before["unknown"])
            rehearsal.accept(self.slots.folder, before["setup"])
            general.global_bypass_cab.row3 = True
            self.device.log.clear()
            after = rehearsal.observe(self.engine, songs)
            self.assertEqual(listing.call_count, 2)
        self.assertEqual(self.device.log, [])
        self.assertEqual(after["changes"], [{"field": "global_bypass_cab", "row": 3, "before": False,
                                             "after": True, "places": [{"song": "Three", "scenes": ["Verse"],
                                                                         "row": 3, "block": 1}]}])
        self.assertFalse(rehearsal.accepted(self.slots.folder)["global_bypass_cab"][2])

    def test_rehearsal_checks_both_stock_mics_by_key_and_keeps_an_unread_capture_library_unknown(self):
        alpha, missing = "CIR_ac", "CIR_bc"
        sound = chain(V30).with_block(0, 0, chain(V30).block(0, 0).set(1, alpha).set(
            9, (alpha, missing) + (alpha,) * 6))
        cap = assets.block_for(assets.Asset("capture", "a" * 64, "Cab test", capture_version=2))
        listing = {"irs": [{"key": assets.IR_ROOT, "files": [{"key": alpha, "name": "Known mic"}]}]}
        first = rehearsal.review({"input": 1}, None, [("Song", sound, None),
                                  ("Capture", sound.with_block(0, 0, cap), None)], listing)
        mic, capture = first["issues"]
        self.assertEqual((mic["key"], mic["scenes"], mic["row"], mic["block"]), (missing, ["B"], 1, 1))
        self.assertIn("missing", mic["problem"])
        self.assertIn("V2 capture", capture["problem"])
        self.assertIn("availability unknown", capture["problem"])

    def test_a_partial_read_does_not_replace_known_settings_and_an_unreadable_record_stays_intact(self):
        setup = {"firmware": "4.1.1", "global_bypass_cab": [True, False, False, False]}
        rehearsal.accept(self.slots.folder, setup)
        rehearsal.accept(self.slots.folder, {"firmware": "4.1.1"})
        self.assertEqual(rehearsal.accepted(self.slots.folder), setup)
        path = self.slots.folder / rehearsal.FILE
        path.write_text('{"setup":{"global_bypass_cab":[]}}', encoding="utf-8")
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "could not be read"):
            rehearsal.accept(self.slots.folder, setup)
        self.assertEqual(path.read_bytes(), before)

    def test_a_usb_routing_change_clears_the_dry_channel_and_unavailable_reads_stay_unknown(self):
        io = protocol.message_class("IOSettings", "4.1")()
        io.settings.usb_port.dry_wet = 0
        original_read = self.device.read_state

        def read(name, **kwargs):
            if name == "IOSettings":
                return io
            if name == "GlobalEQ":
                raise OSError("The unit did not answer")
            return original_read(name, **kwargs)

        with patch.object(self.device, "read_state", side_effect=read):
            rehearsal.observe(self.engine, [])
            self.engine.dry_channel = 1
            rehearsal.observe(self.engine, [])
            self.assertEqual(self.engine.dry_channel, 1)
            io.settings.usb_port.dry_wet = 1
            with patch.object(self.device, "list_directory", return_value=None):
                report = rehearsal.observe(self.engine, [])
        self.assertIsNone(self.engine.dry_channel)
        self.assertEqual(self.engine.usb_routing, 1)
        self.assertIn("global_eq", report["unknown"])
        self.assertIsNone(report["cached"])
        self.assertIn("directory", report["directory_problem"])


class SetupEvidenceTest(StudioCase):
    def test_only_the_measured_cab_row_loses_evidence_when_its_bypass_changes(self):
        studio = self.studio
        first = chain(V30)
        third = Chain((Row(), Row(), first.rows[0]))
        other = chain(PLEXI)
        old = {"firmware": studio.firmware, "calibration": 96, "input": 1, "global_bypass_cab": [False] * 4}
        studio.ear.note_setup(old)
        sounds = [Sound(f"Sound {index}", sound, {"kind": "designed"})
                  for index, sound in enumerate((first, third, other))]
        for sound in sounds:
            key, digest, scene = studio.ear.playing_as(sound)
            sound.heard = {"phrase": key, "digest": digest, "scene": scene,
                           "measurement_context": studio.ear.measurement_context(sound.chain, scene)}
            self.assertIs(studio.ear.heard(sound), sound.heard)
        studio.ear.note_setup({**old, "global_bypass_cab": [False, False, True, False]})
        self.assertIs(studio.ear.heard(sounds[0]), sounds[0].heard)
        self.assertIsNone(studio.ear.heard(sounds[1]))
        self.assertIs(studio.ear.heard(sounds[2]), sounds[2].heard)

    def test_brightness_telemetry_does_not_change_any_measurement_context(self):
        sound = chain(V30)
        general = {"screen_brightness": .1, "global_bypass_cab": {"row1": True}}

        def context(values):
            setup = rehearsal.setup_values({"GeneralSettings": {"value": values}}, firmware="4.1.1", offset=96,
                                           physical_input=1)
            return rehearsal.signal_context(setup, sound, 0)

        self.assertEqual(context(general), context({**general, "screen_brightness": .9}))


if __name__ == "__main__":
    unittest.main()
