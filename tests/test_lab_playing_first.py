"""Playing first (docs/PLAYING_FIRST.md): one sound on the unit, put there the quickest way; a change written in
place while the guitar plays on; a sound built once stored into the cache while the guitar is idle; A and B side
by side only when comparing; and nothing borrowing the unit while the guitar is in use."""

import sys as _sys, pathlib as _pathlib; _sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import isolated  # noqa: E402,F401  (a data folder of its own; no way to the real unit, driver or Codex)
import hidden_tk  # noqa: E402,F401  (keeps every window off the screen)
import time
import unittest

from lab.qc.engine import _covers
from lab.sound import catalog
from lab.sound.sounds import Sound

from support import (DEFAULT_SIZE, GREENBACK, HIWATT, PLEXI, SMALLEST_SIZE, V30, DeskCase, EngineCase, StudioCase,
                     chain, inside, phrase)


def gain(model):
    return catalog.model(model).index("GAIN")


class PresentTest(EngineCase):
    def writes(self):
        return [call for call, _ in self.device.log]

    def test_the_first_sound_is_built_and_played_from_the_build_slot_without_storing_it_first(self):
        how = self.engine.present("b", chain(PLEXI, V30))
        self.assertEqual(how, "build")
        self.assertNotIn("save", self.writes())
        self.engine.play("b", "guitar")
        self.assertEqual(self.engine.mode, "guitar")

    def test_a_save_uses_the_present_or_cached_chain_without_adding_the_blocks_again(self):
        sound = chain(PLEXI, V30)
        self.engine.present("b", sound)
        for name in ("Here", "Cached"):
            if name == "Cached":
                self.engine.present("b", sound)
                self.engine.keep()
                self.engine.present("b", chain(HIWATT, V30))
            self.device.log.clear()
            self.engine.save(sound, name)
            self.assertNotIn("add", self.writes())
            self.assertEqual(self.writes().count("save"), 1)

    def test_a_new_sound_starts_at_its_own_level_and_keeps_scene_mutes(self):
        from dataclasses import replace
        from qc_mcp import leveling

        self.engine.present("b", chain(PLEXI, V30))
        self.engine.play("b", "guitar")
        self.engine.level("b", 6.)
        base = chain(HIWATT, V30)
        mutes = (0., 1.) * 4
        row = replace(base.rows[0], output=((catalog.LANE_MUTE, mutes),))
        song = base.with_row(0, row)
        self.assertEqual(song.scenes_in_use(), 8)
        self.engine.present("b", song, initial=(0., None, 1, {}))
        output = dict(self.unit.read().rows[0].output)
        self.assertEqual(output[catalog.LANE_MUTE], mutes)
        self.assertAlmostEqual(leveling.db_of(output[catalog.LANE_VOLUME]), 0., places=3)
        self.assertEqual(self.unit.scene(), 1)

    def test_a_small_change_is_written_in_place_and_the_guitar_stays_connected(self):
        first = chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 5}})
        self.engine.present("b", first)
        self.engine.play("b", "guitar")
        self.device.log.clear()
        louder = chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 8, "TREBLE": 6}})
        self.assertEqual(self.engine.present("b", louder, revision=True), "in place")
        self.assertNotIn("recall", self.writes())
        self.assertNotIn(("route", (0, 0, 0)), [(call, args[:3]) for call, args in self.device.log
                                                if call == "route"])   # the row was never disconnected
        held = self.unit.read()
        self.assertAlmostEqual(held.block(0, 0).display(gain(PLEXI)), 8, places=2)
        self.assertNotEqual(held.rows[0].inlet, 0)                  # the guitar still goes in

    def test_going_back_writes_every_value_as_it_was_not_what_the_slot_holds_now(self):
        first = chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 5}})
        self.engine.present("b", first)
        treble = catalog.model(PLEXI).index("TREBLE")
        was = self.unit.read().block(0, 0).display(treble)
        self.engine.present("b", chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 5, "TREBLE": was + 3}}), revision=True)
        self.assertFalse(_covers(chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 5, "TREBLE": 1}}), first))
        self.assertEqual(self.engine.present("b", first, revision=True), "in place")    # Undo, as it were
        self.assertAlmostEqual(self.unit.read().block(0, 0).display(treble), was, places=2)

    def test_a_sound_built_is_stored_into_the_cache_later_and_coming_back_to_it_is_a_recall(self):
        first, other = chain(PLEXI, V30), chain(HIWATT, GREENBACK)
        self.engine.present("b", first)
        self.assertTrue(self.engine.keep())
        self.assertIsNotNone(self.slots.cached(first.slot_key()))
        self.assertFalse(self.engine.keep())                 # once
        self.engine.present("a", other)                     # a sound of its own: built
        self.assertEqual(self.engine.present("b", first), "recall")

    def test_switching_to_another_sound_stores_the_one_left_and_switching_back_is_a_recall(self):
        first, other = chain(PLEXI, V30), chain(HIWATT, GREENBACK)
        self.engine.present("b", first)
        self.engine.play("b", "guitar")
        self.device.log.clear()
        self.assertEqual(self.engine.present("a", other), "build")       # never written over the first in place
        self.assertIsNotNone(self.slots.cached(first.slot_key()))          # the one left was stored on the way
        self.assertEqual(self.engine.present("b", first), "recall")
        self.assertEqual(self.engine.present("a", other), "recall")
        self.assertEqual(self.engine.mode, "guitar")                     # and the guitar goes on through each
        self.assertNotEqual(self.unit.read().rows[0].inlet, 0)

    def test_a_sound_not_on_show_is_built_into_the_cache_and_the_one_played_comes_back_as_it_was(self):
        played, song = chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 5}}), chain(HIWATT, GREENBACK)
        self.engine.present("b", played)
        self.engine.play("b", "guitar")
        self.assertTrue(self.engine.cache(song))
        self.assertIsNotNone(self.slots.cached(song.slot_key()))
        self.assertIsNotNone(self.slots.cached(played.slot_key()))         # stored on the way out
        held = self.unit.read()
        self.assertAlmostEqual(held.block(0, 0).display(gain(PLEXI)), 5, places=2)    # back on the one played
        self.assertNotEqual(held.rows[0].inlet, 0)                       # and the guitar goes in again
        self.assertEqual(self.engine.mode, "guitar")
        self.device.log.clear()
        self.assertTrue(self.engine.cache(song))                         # already there: nothing done
        self.assertEqual(self.device.log, [])
        self.assertEqual(self.engine.present("a", song), "recall")

    def test_a_stopped_build_still_brings_back_the_sound_played(self):
        import threading

        from lab.qc.unit import Stopped

        played = chain(PLEXI, V30)
        self.engine.present("b", played)
        stop = threading.Event()
        stop.set()
        with self.assertRaises(Stopped):
            self.engine.cache(chain(HIWATT, GREENBACK), stop=stop)
        self.assertIsNone(self.slots.cached(chain(HIWATT, GREENBACK).slot_key()))
        self.assertEqual(self.unit.read().block(0, 0).model, PLEXI)

    def test_a_sound_whose_output_volume_differs_by_scene_is_built_and_played_with_each_scene_at_its_own_level(self):
        from dataclasses import replace

        from qc_mcp import leveling

        own = (0., 0., -4., 2., 0., 0., 0., 0.)
        base = chain(PLEXI, V30)
        row = base.rows[0]
        sound = base.with_row(0, replace(row, output=tuple({**dict(row.output),
                                                            catalog.LANE_VOLUME: tuple(map(leveling.norm_of, own))}
                                                           .items())))
        self.assertEqual(self.engine.present("b", sound), "build")
        self.engine.play("b", "guitar")
        held = dict(self.unit.read().rows[0].output)[catalog.LANE_VOLUME]
        self.assertIsInstance(held, tuple)
        played = [leveling.db_of(value) for value in held]
        for scene in range(8):
            self.assertAlmostEqual(played[scene] - played[0], own[scene], places=1)

    def test_the_phrase_playing_is_never_interrupted_to_store(self):
        self.engine.present("b", chain(PLEXI, V30))
        self.engine.play("b", "phrase", phrase())
        try:
            self.assertFalse(self.engine.keep())
        finally:
            self.engine.quiet()


class VolumeTest(unittest.TestCase):
    def test_level_routing_and_names_have_the_right_scope_for_reuse(self):
        from dataclasses import replace
        from lab.tools.levels import with_volume

        base = chain(V30)
        louder = with_volume(base, 6.)[0]
        self.assertEqual(base.digest(), louder.digest())
        self.assertNotEqual(base.slot_key(), louder.slot_key())
        self.assertNotEqual(base.audio_key(), louder.audio_key())
        self.assertNotEqual(base.audio_key(), base.with_row(0, replace(base.rows[0], inlet=7)).audio_key())
        named = replace(base, labels=("Verse", "Solo"))
        self.assertNotEqual(base.slot_key(), named.slot_key())
        self.assertEqual(base.audio_key(), named.audio_key())


    def test_volume_moves_the_output_faders_then_a_clean_trim_and_never_the_amp(self):
        from lab.qc.unit import CEILING_DB
        from lab.tools.levels import volume_of, with_volume

        sound = chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 6, "TREBLE": 4}})
        louder, applied = with_volume(sound, 4.)
        self.assertEqual((applied, volume_of(louder)), (4., 4.))
        self.assertEqual(louder.block(0, 0), sound.block(0, 0))             # the amp as it was
        self.assertEqual(len(louder.blocks), 2)                             # the fader, no trim yet
        loudest, applied = with_volume(louder, 6.)
        self.assertEqual(applied, 6.)
        self.assertEqual(loudest.blocks[-1][2].model, catalog.GAIN_BLOCK)   # past the ceiling: a trim at the end
        self.assertLessEqual(volume_of(loudest) - loudest.blocks[-1][2].display(0), CEILING_DB)
        back, applied = with_volume(loudest, -3.)
        self.assertEqual(applied, -3.)
        self.assertAlmostEqual(back.blocks[-1][2].display(0), loudest.blocks[-1][2].display(0) - 3, places=1)


class PlayModeTest(StudioCase):
    def test_play_puts_the_chosen_sound_alone_and_compare_puts_a_and_b_side_by_side(self):
        self.put_two()
        self.assertEqual((self.studio.state.compare, self.studio.state.shown), (False, "single"))
        self.studio.compare()
        self.settle()
        self.assertEqual(self.studio.state.shown, "pair")
        self.studio.compare()
        self.settle()
        self.assertEqual(self.studio.state.shown, "single")

    def test_a_change_while_the_guitar_plays_is_written_in_place_and_it_plays_on(self):
        self.put_two()
        self.studio.play("guitar")
        self.settle()
        asked, call = [], self.host.call

        def noting(name, *args, **options):
            asked.append(name)
            return call(name, *args, **options)

        self.host.call = noting
        sound = self.studio.sound("b")
        self.studio.set_block(0, 0, {"GAIN": 7}, "hotter")
        self.settle()
        self.assertEqual(self.studio.state.mode, "guitar")
        self.assertIn("present", asked)
        self.assertNotIn("quiet", asked)
        self.assertNotEqual(self.studio.sound("b").id, sound.id)

    def test_choosing_the_other_side_is_another_sound_and_a_change_or_undo_is_a_revision(self):
        self.put_two()
        asked, call = [], self.host.call

        def noting(name, *args, **options):
            if name == "present":
                asked.append((args[0], options.get("revision")))
            return call(name, *args, **options)

        self.host.call = noting
        self.studio.select("a")
        self.settle()
        self.studio.set_block(0, 0, {"GAIN": 7}, "hotter")
        self.settle()
        self.studio.undo()
        self.settle()
        self.studio.select("b")
        self.settle()
        self.assertEqual(asked, [("a", False), ("a", True), ("a", True), ("b", False)])

    def test_the_volume_is_a_change_written_in_place_and_heard_louder(self):
        self.put_two()
        self.studio.play("guitar")
        self.settle()
        before = self.studio.sound("b")
        self.studio.volume(3.)
        self.settle()
        after = self.studio.sound("b")
        self.assertEqual(after.parent, before.id)
        self.assertEqual(self.studio.state.mode, "guitar")
        self.assertIn("Volume +3.0 dB", self.studio.state.status)

    def test_with_the_guitar_live_a_turn_is_not_checked_by_listening_until_a_long_quiet(self):
        self.put_two()
        self.studio.settle_seconds, self.studio.ear.idle_seconds = 0., 0.
        self.studio.play("guitar")
        self.settle()
        asked, call = [], self.host.call

        def noting(name, *args, **options):
            asked.append(name)
            return call(name, *args, **options)

        self.host.call = noting
        self.studio.turn({"brightness": .3}, "b")
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            self.studio.poll()
            time.sleep(.02)
        self.assertNotIn("hear", asked)
        self.assertNotIn("hear_shaped", asked)


class PlayDeskTest(DeskCase):
    def test_playing_shows_the_chosen_sound_alone_with_undo_and_comparing_shows_both(self):
        self.put("a", Sound("Reference", chain(PLEXI, V30), {"kind": "designed"}))
        self.put("b", Sound("Trying", chain(HIWATT, GREENBACK), {"kind": "designed"}))
        desk = self.desk
        for size in (DEFAULT_SIZE, SMALLEST_SIZE):
            self.resize(size)
            self.assertTrue(desk.tiles["b"][0].winfo_ismapped() and inside(desk.tiles["b"][0], self.root), size)
            self.assertFalse(desk.tiles["a"][0].winfo_ismapped(), size)
            self.assertTrue(desk.undo_link.winfo_ismapped(), size)
            self.assertFalse(desk.copy_link.winfo_ismapped() or desk.blind_link.winfo_ismapped(), size)
            self.assertGreater(desk.tiles["b"][0].winfo_width(), size[0] // 2, size)   # it takes both places
        desk.compare_letters[0].event_generate("<ButtonRelease-1>")
        self.pump()
        self.assertTrue(self.studio.state.compare)
        for side in ("a", "b"):
            self.assertTrue(desk.tiles[side][0].winfo_ismapped(), side)
        self.assertTrue(desk.copy_link.winfo_ismapped())
        self.studio.select("a")
        self.pump()
        desk.compare_symbol.event_generate("<ButtonRelease-1>")
        self.pump()
        self.assertTrue(desk.tiles["a"][0].winfo_ismapped())       # playing the one chosen last
        self.assertFalse(desk.tiles["b"][0].winfo_ismapped())


if __name__ == "__main__":
    unittest.main()
