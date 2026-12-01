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
        self.assertEqual([sets.status(item) for item in sets.current()["items"]], ["saved", "saved", "waiting"])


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

    def test_nothing_is_readied_while_the_set_is_closed(self):
        sound = Sound("One", chain(PLEXI, V30), {"kind": "designed"})
        self.studio.store.save(sound)
        self.studio.sets.current()["items"].append({"request": "One", "round": None, "sound": sound.id})
        self.settle()
        self.assertFalse(self.studio.sets.ready)


class SetlistDeskTest(DeskCase):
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
