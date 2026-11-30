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

    def test_a_small_change_is_written_in_place_and_the_guitar_stays_connected(self):
        first = chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 5}})
        self.engine.present("b", first)
        self.engine.play("b", "guitar")
        self.device.log.clear()
        louder = chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 8, "TREBLE": 6}})
        self.assertEqual(self.engine.present("b", louder), "in place")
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
        self.engine.present("b", chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 5, "TREBLE": was + 3}}))
        self.assertFalse(_covers(chain(PLEXI, V30, **{str(PLEXI): {"GAIN": 5, "TREBLE": 1}}), first))
        self.assertEqual(self.engine.present("b", first), "in place")        # Undo, as it were
        self.assertAlmostEqual(self.unit.read().block(0, 0).display(treble), was, places=2)

    def test_a_sound_built_is_stored_into_the_cache_later_and_coming_back_to_it_is_a_recall(self):
        first, other = chain(PLEXI, V30), chain(HIWATT, GREENBACK)
        self.engine.present("b", first)
        self.assertTrue(self.engine.keep())
        self.assertIsNotNone(self.slots.cached(first.digest()))
        self.assertFalse(self.engine.keep())                 # once
        self.engine.present("a", other)                     # a sound of its own: built
        self.assertEqual(self.engine.present("b", first), "recall")

    def test_the_phrase_playing_is_never_interrupted_to_store(self):
        self.engine.present("b", chain(PLEXI, V30))
        self.engine.play("b", "phrase", phrase())
        try:
            self.assertFalse(self.engine.keep())
        finally:
            self.engine.quiet()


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
