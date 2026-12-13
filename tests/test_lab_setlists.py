"""Setlists: songs in the order they are played, each with the sound chosen for it. A song added has its ideas
asked for in the background, one song at a time, without taking over the tile; picking a song puts its sound on
the tile; the set is saved to the unit in its order, numbered; and the set is a mode of the desk, in A's place."""

import sys as _sys, pathlib as _pathlib; _sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import isolated  # noqa: E402,F401  (a data folder of its own; no way to the real unit, driver or Codex)
import hidden_tk  # noqa: E402,F401  (keeps every window off the screen)
from dataclasses import replace
import json
import unittest

from lab.desk.setlists import FILE, Setlists
from lab.sound import design
from lab.sound.sounds import Sound

from gallery import a_round
from support import DEFAULT_SIZE, GREENBACK, HIWATT, PLEXI, SMALLEST_SIZE, V30, DeskCase, StudioCase, chain, inside


class SetlistTest(StudioCase):
    def answering(self):
        self.studio.assistant.run = lambda *args, **options: a_round()

    def test_songs_added_have_their_ideas_asked_for_one_at_a_time_without_taking_the_tile(self):
        self.put_two()
        b = self.studio.state.b
        asked = []
        self.studio.assistant.run = lambda prompt, *args, **options: (asked.append(prompt), a_round())[1]
        sets = self.studio.sets
        sets.add("Comfortably Numb")
        sets.add("Back in Black")
        self.assertEqual(sets.asking, "Comfortably Numb")              # one at a time
        self.assertEqual(sets.queue, ["Back in Black"])
        self.settle()
        items = sets.current()["items"]
        self.assertTrue(all(item["round"] for item in items))
        self.assertEqual([sets.status(item) for item in items], ["ideas", "ideas"])
        self.assertEqual(len(asked), 2)
        self.assertEqual(self.studio.state.b, b)                       # nothing taken over

    def test_a_songs_ideas_are_each_the_whole_song_in_one_preset_its_parts_as_scenes(self):
        asked = []
        self.studio.assistant.run = lambda prompt, *args, **options: (asked.append(prompt), a_round())[1]
        self.studio.sets.add("Comfortably Numb")
        self.settle()
        self.studio.asking.new_round("a warm clean sound")         # asked on the desk: one sound, as before
        self.settle()
        self.assertIn(design.sections("stage"), asked[0])
        self.assertNotIn(design.sections("stage"), asked[1])
        self.studio.sets.pick(0)
        self.settle()
        self.studio.round_forward()
        self.settle()
        self.assertIn(design.sections("stage"), asked[2])

    def test_a_songs_line_names_its_parts_in_the_order_the_footswitches_hold_them(self):
        sound = Sound("Numb", replace(chain(PLEXI, V30), labels=("Verse", "Chorus", "", "Solo")),
                      {"kind": "designed"})
        self.studio.store.save(sound)
        item = {"request": "Comfortably Numb", "round": None, "sound": sound.id}
        self.assertEqual(self.studio.sets.parts(item), ["Verse", "Chorus", "Solo"])
        self.assertEqual(self.studio.sets.parts({**item, "sound": None}), [])

    def test_a_song_picked_shows_its_ideas_and_the_sound_chosen_is_kept_for_it(self):
        self.answering()
        sets = self.studio.sets
        sets.add("Comfortably Numb")
        self.settle()
        sets.pick(0)
        self.settle()
        found = self.studio.round()
        self.assertEqual(found["id"], sets.current()["items"][0]["round"])
        self.studio.step(1)
        self.settle()
        sets.use()
        chosen = self.studio.state.b
        self.assertEqual(sets.status(sets.current()["items"][0]), "chosen")
        self.studio.put("b", Sound("Something else", chain(HIWATT, V30), {"kind": "designed"}))
        self.settle()
        sets.pick(0)
        self.settle()
        self.assertEqual(self.studio.state.b, chosen)                  # the song's own sound comes back

    def test_a_set_is_kept_reordered_renamed_and_read_again_at_the_next_start(self):
        self.answering()
        sets = self.studio.sets
        for song in ("One", "Two", "Three"):
            sets.add(song)
        self.settle()
        sets.move(2, 0)
        sets.remove(1)
        self.assertTrue(sets.rename("Friday"))
        sets.new_set()
        sets.open_set("Friday")
        again = Setlists(self.studio)
        self.assertEqual([item["request"] for item in again.current()["items"]], ["Three", "Two"])
        self.assertEqual(again.names(), ["Friday", "Set 1"])

    def test_a_file_that_cannot_be_read_is_set_aside_not_written_over(self):
        (self.folder / FILE).write_text("{not json", encoding="utf-8")
        sets = Setlists(self.studio)
        self.assertTrue((self.folder / (FILE + ".bad")).exists())
        self.assertEqual(sets.current()["items"], [])

    def test_an_unfinished_request_can_be_retried_after_reopening(self):
        sets = self.studio.sets
        sets.current()["items"].append({"request": "Song"})
        sets.keep()
        again = Setlists(self.studio)
        self.studio.assistant.run = lambda *args, **options: a_round()
        item = again.current()["items"][0]
        self.assertEqual(again.status(item), "failed")
        again.pick(0)
        self.settle()
        self.assertEqual(again.status(item), "ideas")

    def test_when_setting_aside_an_incomplete_set_fails_the_file_is_never_overwritten(self):
        from unittest.mock import patch
        from pathlib import Path

        path = self.folder / FILE
        path.write_text('{"sets":[{}]}', encoding="utf-8")
        with patch.object(Path, "rename", side_effect=OSError("Locked")):
            sets = Setlists(self.studio)
        with self.assertRaises(OSError):
            sets.keep()
        self.assertEqual(path.read_text(encoding="utf-8"), '{"sets":[{}]}')

    def test_the_set_is_saved_to_the_unit_in_its_order_numbered(self):
        sets = self.studio.sets
        for name, models in (("First song", (PLEXI, V30)), ("Second song", (HIWATT, V30))):
            sound = Sound(name, chain(*models), {"kind": "designed"})
            self.studio.store.save(sound)
            sets.current()["items"].append({"request": name, "round": None, "sound": sound.id})
        sets.current()["items"].append({"request": "Not ready", "round": None, "sound": None})
        sets.save_set()
        self.settle(60)
        saved = [self.studio.store.sound(item["sound"]).saved for item in sets.current()["items"][:2]]
        self.assertEqual([found["name"] for found in saved], ["01 First song", "02 Second song"])
        self.assertLess(saved[0]["slot"]["position"], saved[1]["slot"]["position"])
        self.assertIn("1 without a sound yet", self.studio.state.status)
        self.assertEqual([sets.status(item) for item in sets.current()["items"]], ["saved", "saved", "failed"])


class SetLevelsTest(StudioCase):
    def choose(self, *chains):
        sets = self.studio.sets
        for number, found in enumerate(chains, 1):
            sound = Sound(f"Song {number}", found, {"kind": "designed"})
            self.studio.store.save(sound)
            sets.current()["items"].append({"request": f"Song {number}", "round": None, "sound": sound.id})
        return sets

    def loudness(self, sounds):
        from lab.tools.common import heard_chain

        readings = self.host.call("lab.tools.levels.measure_sounds",
                                  {str(n): heard_chain(sound) for n, sound in enumerate(sounds)},
                                  self.studio.phrase[1]).result(60)
        return [readings[str(n)]["lufs"] for n in range(len(sounds))]

    def test_the_songs_are_brought_to_one_loudness_in_their_own_levels_never_the_amp(self):
        sets = self.choose(chain(V30, gain_db=-8.), chain(V30), chain(V30, gain_db=-3.))
        before = [self.studio.store.sound(item["sound"]) for item in sets.current()["items"]]
        self.assertGreater(max(self.loudness(before)) - min(self.loudness(before)), 6)
        self.assertFalse(sets.matched())
        sets.match_levels()
        self.settle(60)
        after = [self.studio.store.sound(item["sound"]) for item in sets.current()["items"]]
        heard = self.loudness(after)
        self.assertLess(max(heard) - min(heard), 1.)
        self.assertTrue(sets.matched())
        self.assertEqual(after[0].id, before[0].id)                     # the quietest is left as it is
        for old, new in zip(before[1:], after[1:]):
            self.assertEqual(new.parent, old.id)                        # a new version of the song's sound
            self.assertEqual(new.chain.block(0, 0), old.chain.block(0, 0))
        self.assertIn("LUFS", self.studio.state.status)

    def test_moving_a_song_during_measurement_does_not_replace_another_songs_sound(self):
        sets = self.choose(chain(V30, gain_db=-8.), chain(V30))
        items = sets.current()["items"]
        original = [item["sound"] for item in items]
        sets.match_levels()
        sets.move(0, 1)
        self.settle()
        self.assertEqual([item["sound"] for item in items], original[::-1])
        self.assertFalse(sets.matched())

    def test_scene_faders_are_matched_without_losing_their_offsets_and_another_phrase_needs_a_new_match(self):
        from qc_mcp import leveling
        from lab.sound import catalog
        from support import phrase

        song = chain(V30)
        values = tuple(map(leveling.norm_of, (0., 3.) * 4))
        changing = song.with_row(0, replace(song.rows[0], output=((catalog.LANE_VOLUME, values),)))
        sets = self.choose(chain(V30, gain_db=-8.), changing)
        sets.match_levels()
        self.settle(60)
        self.assertTrue(sets.matched(), self.studio.state.status)
        songs = [self.studio.store.sound(item["sound"]) for item in sets.current()["items"]]
        quiet, loud = self.loudness(songs)
        self.assertLess(abs(quiet - loud), 1.)
        faders = dict(songs[1].chain.rows[0].output)[catalog.LANE_VOLUME]
        self.assertAlmostEqual(leveling.db_of(faders[1]) - leveling.db_of(faders[0]), 3., delta=.1)
        self.studio.use_phrase("another", phrase())
        self.assertFalse(sets.matched())

    def test_retry_after_an_interrupted_save_keeps_the_confirmed_prefix_and_checks_shape(self):
        from unittest.mock import patch
        from lab.qc.engine import Engine

        sets = self.choose(chain(PLEXI, V30), chain(HIWATT, V30))
        first, second = sets.current()["items"]
        second["request"] = "Artist / Title"
        writes = []
        save = Engine.save

        def interrupted(engine, chain, name, knobs, **options):
            writes.append(name)
            if len(writes) == 2:
                raise RuntimeError("Interrupted")
            return save(engine, chain, name, knobs, **options)

        with patch.object(Engine, "save", interrupted):
            sets.save_set()
            self.settle()
            self.assertEqual(sets.status(first), "saved")
            self.assertEqual(sets.status(second), "chosen")
            sets.save_set()
            self.settle()
        self.assertEqual(writes, ["01 Song 1", "02 Artist Title", "02 Artist Title"])
        self.assertEqual(sets.status(second), "saved")
        sound = self.studio.store.sound(first["sound"])
        sound.knobs = {"drive": .5}
        self.studio.store.save(sound)
        self.assertEqual(sets.status(first), "chosen")

    def test_a_song_is_matched_by_its_first_part_and_its_solo_keeps_its_lift(self):
        from lab.tools.common import heard_chain
        from lab.tools.levels import with_trim

        lifted, _ = with_trim(replace(chain(V30, gain_db=-6.), labels=("Verse", "Solo")), 3., scene=1)
        sets = self.choose(lifted, chain(V30))
        sets.match_levels()
        self.settle(60)
        song = self.studio.store.sound(sets.current()["items"][0]["sound"])
        readings = self.host.call("lab.tools.levels.measure_sounds",
                                  {"verse": heard_chain(song), "solo": heard_chain(song),
                                   "other": heard_chain(self.studio.store.sound(sets.current()["items"][1]["sound"]))},
                                  self.studio.phrase[1], {"verse": 0, "solo": 1}).result(60)
        self.assertLess(abs(readings["verse"]["lufs"] - readings["other"]["lufs"]), 1.)
        self.assertAlmostEqual(readings["solo"]["lufs"] - readings["verse"]["lufs"], 3., delta=.5)

    def test_a_song_whose_sound_changed_since_is_no_longer_matched(self):
        sets = self.choose(chain(V30, gain_db=-6.), chain(V30))
        sets.match_levels()
        self.settle(60)
        self.assertTrue(sets.matched())
        other = Sound("Another", chain(PLEXI, V30), {"kind": "designed"})
        self.studio.store.save(other)
        sets.current()["items"][1]["sound"] = other.id
        self.assertFalse(sets.matched())

    def test_one_song_is_not_a_set_to_match(self):
        sets = self.choose(chain(V30))
        sets.match_levels()
        self.assertIn("two songs or more", self.studio.state.status)


class SetReadyTest(StudioCase):
    idle_seconds = 0

    def test_the_songs_are_built_into_the_cache_while_the_guitar_rests_and_going_to_one_is_a_recall(self):
        sets = self.studio.sets
        for name, models in (("One", (PLEXI, V30)), ("Two", (HIWATT, V30)), ("Three", (HIWATT, GREENBACK))):
            sound = Sound(name, chain(*models), {"kind": "designed"})
            self.studio.store.save(sound)
            sets.current()["items"].append({"request": name, "round": None, "sound": sound.id})
        self.studio.setlist(True)
        sets.pick(0)
        self.until(lambda: all(sets.is_ready(item) for item in sets.current()["items"]), 60, "the set readied")
        presented = []
        call = self.host.call

        def watched(name, *args, **options):
            future = call(name, *args, **options)
            if name == "present":
                future.add_done_callback(lambda done: presented.append(done.result()))
            return future

        self.host.call = watched
        sets.pick(2)
        self.until(lambda: presented, 30, "the song put up")
        self.assertEqual(presented, ["recall"])

    def test_songs_are_readied_without_a_phrase_and_the_dot_expires_on_eviction(self):
        self.studio.phrase = None
        sets = self.studio.sets
        for model in (PLEXI, HIWATT):
            sound = Sound("Song", chain(model, V30), {"kind": "designed"})
            self.studio.store.save(sound)
            sets.current()["items"].append({"request": "Song", "sound": sound.id})
        self.studio.setlist(True)
        sets.pick(0)
        items = sets.current()["items"]
        self.until(lambda: all(sets.is_ready(item) for item in items))
        for i in range(32):
            self.host.call("cache", chain(V30, gain_db=-.3 * (i + 1))).result(10)
        self.assertFalse(sets.is_ready(items[1]))

    def test_nothing_is_readied_while_the_set_is_closed(self):
        sound = Sound("One", chain(PLEXI, V30), {"kind": "designed"})
        self.studio.store.save(sound)
        self.studio.sets.current()["items"].append({"request": "One", "round": None, "sound": sound.id})
        self.settle()
        self.assertFalse(self.studio.sets.ready)


class SetSaveTest(StudioCase):
    def setUp(self):
        from unittest.mock import patch
        from lab.qc import sim

        self.device = sim.SimUnit()
        with patch.object(sim, "SimUnit", return_value=self.device):
            super().setUp()
        self.sets = self.studio.sets

    def choose(self, *models):
        items = self.sets.current()["items"]
        for number, model in enumerate(models, 1):
            sound = Sound(f"Song {number}", chain(model, V30), {"kind": "designed"})
            self.studio.store.save(sound)
            items.append({"request": sound.name, "sound": sound.id})
        self.sets.keep()
        return items

    def save(self):
        self.device.log.clear()
        self.sets.save_set()
        self.settle()
        return [args for operation, args in self.device.log if operation == "save"]

    def test_repeating_a_set_verifies_every_preset_and_restores_the_player_scene_without_writing(self):
        items = self.choose(PLEXI, HIWATT, PLEXI)
        position = self.device.position.copy()
        self.device.scene = 4
        self.assertEqual(len(self.save()), 3)
        self.assertEqual(self.device.position, position)
        self.assertEqual(self.device.scene, 4)
        targets = [(item["receipt"]["slot"]["folder_key"], item["receipt"]["slot"]["position"]) for item in items]
        self.assertEqual(self.save(), [])
        self.assertEqual([args for name, args in self.device.log if name == "recall"][:-1], targets)
        self.assertEqual(self.device.position, position)
        self.assertEqual(self.device.scene, 4)

    def test_a_selected_empty_switch_is_skipped_and_given_back(self):
        from lab.qc.sim import TONE_LAB

        self.choose(PLEXI, HIWATT)
        self.device.player_selects(TONE_LAB, 0)
        start = self.device.position.copy()
        self.assertEqual([args[1] for args in self.save()], [1, 2])
        self.assertNotIn((TONE_LAB, 0), self.device.slots)
        self.assertEqual(self.device.position, start)

    def test_a_same_name_replacement_stops_reuse_and_fresh_slots_leave_it_alone(self):
        items = self.choose(PLEXI, HIWATT)
        self.save()
        receipt = items[0]["receipt"]
        slot = receipt["slot"]
        address = slot["folder_key"], slot["position"]
        self.device.save_slot(*address, receipt["name"], [(HIWATT, {})])
        replacement = self.device.slots[address]
        self.assertEqual(self.save(), [])
        self.assertIn("changed", self.studio.state.status)
        self.assertIn("changed", self.sets.layout()[0][1][2])
        self.sets.toggle_placement()
        self.assertTrue(self.sets.fresh)
        self.assertEqual([args[1] for args in self.save()], [2, 3])
        self.assertEqual(self.device.slots[address], replacement)

    def test_a_save_that_discovers_a_recall_waits_for_the_player_to_choose_verify(self):
        self.choose(PLEXI, HIWATT)
        self.save()
        self.device.log.clear()
        self.sets.save_set(verify_recall=False)
        self.settle()
        self.assertTrue(self.sets.verify_needed)
        self.assertIn("Verify and save", self.studio.state.status)
        self.assertEqual(self.device.log, [])

    def test_a_lost_write_reply_is_reconciled_after_reopening_the_local_set(self):
        from unittest.mock import patch

        self.choose(PLEXI, HIWATT, PLEXI)
        writer = self.device.write_preset_file

        def lost_reply(folder, position, name):
            writer(folder, position, name)
            if name == "02 Song 2":
                raise RuntimeError("The reply was lost.")

        with patch.object(self.device, "write_preset_file", lost_reply):
            self.assertEqual([args[1] for args in self.save()], [0, 1])
        self.assertTrue(self.sets.interrupted())
        self.sets = self.studio.sets = Setlists(self.studio)
        self.assertEqual([args[1] for args in self.save()], [2])
        self.assertFalse(self.sets.interrupted())
        self.assertEqual([item["receipt"]["slot"]["position"] for item in self.sets.current()["items"]], [0, 1, 2])

    def test_reordering_previews_both_switch_sequences_without_touching_the_unit(self):
        self.choose(PLEXI, HIWATT, PLEXI)
        self.save()
        self.device.log.clear()
        self.sets.move(1, 2)
        rows, ordered, consecutive = self.sets.layout()
        self.assertEqual(([found[0] for found in rows.values()], ordered, consecutive), (["1A", "1D", "1E"], 2, 3))
        self.sets.toggle_placement()
        self.assertEqual([found[0] for found in self.sets.layout()[0].values()], ["1D", "1E", "1F"])
        self.assertEqual(self.device.log, [])
        self.assertEqual([args[1] for args in self.save()], [3, 4, 5])


class SetlistDeskTest(DeskCase):
    def test_song_actions_fit_beside_shape_and_changing_one_row_leaves_the_others_alone(self):
        from lab.desk.theme import GLYPH
        from support import phrase

        self.studio.use_phrase("test", phrase())
        self.studio.setlist(True)
        sets = self.studio.sets
        for i in range(5):
            sound = Sound(f"British Crunch {i}", chain(PLEXI, V30), {"kind": "designed"})
            self.studio.store.save(sound)
            sets.current()["items"].append({"request": f"A song for Friday {i}", "sound": sound.id})
        sets.pick(0)
        self.pump()
        self.desk.toggle("Shape")
        view = self.desk.setlist_view
        for size in (SMALLEST_SIZE, DEFAULT_SIZE):
            self.resize(size)
            self.pump()
            actions = [w for w in view.rows[0].winfo_children()
                       if "text" in w.keys() and w["text"] in (GLYPH["use"], GLYPH["not this"])]
            self.assertEqual(len(actions), 2)
            for part in (view.level, view.placement, view.save, *actions):
                self.assertTrue(part.winfo_ismapped() and inside(part, self.root))
                self.assertGreaterEqual(part.winfo_width(), part.winfo_reqwidth())
        first, second = view.rows[:2]
        sets.current()["items"][1]["request"] = "Another song"
        self.desk.paint()
        self.assertIs(view.rows[0], first)
        self.assertIsNot(view.rows[1], second)

    def test_the_set_takes_as_place_beside_the_sound_and_its_songs_are_picked_there(self):
        self.studio.assistant.run = lambda *args, **options: a_round()
        self.put("b", Sound("Trying", chain(PLEXI, V30), {"kind": "designed"}))
        desk = self.desk
        desk.setlist_glyph.event_generate("<ButtonRelease-1>")
        self.pump()
        self.assertTrue(self.studio.state.setlist)
        view = desk.setlist_view
        view.add_line.insert(0, "Comfortably Numb")
        view.added()
        self.pump()
        for size in (DEFAULT_SIZE, SMALLEST_SIZE):
            self.resize(size)
            for part in (view.frame, desk.tiles["b"][0], view.add_line, view.save):
                self.assertTrue(part.winfo_ismapped() and inside(part, self.root), (size, part))
            self.assertFalse(desk.tiles["a"][0].winfo_ismapped(), size)
            self.assertLess(view.frame.winfo_rootx(), desk.tiles["b"][0].winfo_rootx(), size)
        self.assertEqual(len(view.rows), 1)
        self.assertEqual(str(view.save.cget("state")), "disabled")          # nothing chosen yet
        self.studio.sets.pick(0)
        self.pump()
        self.studio.sets.use()
        self.pump()
        self.assertEqual(str(view.save.cget("state")), "normal")
        desk.compare_symbol.event_generate("<ButtonRelease-1>")          # comparing closes the set
        self.pump()
        self.assertFalse(self.studio.state.setlist or view.frame.winfo_ismapped())
        self.assertTrue(json.loads((self.home / FILE).read_text(encoding="utf-8"))["sets"][0]["items"])


if __name__ == "__main__":
    unittest.main()
