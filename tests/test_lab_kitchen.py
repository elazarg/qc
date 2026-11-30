"""The kitchen: the same studio as the desk, in the words of cooking, in the place of everything below the top row.

What it knows (`lab.kitchen.larder`): a chain laid out by course, the tastes a dish has, ways to prepare an
ingredient and what could take its place. What it does: it opens and closes in place and comes back at the next
start, and what is done in it (a substitute, a preparation, an ingredient left out, a taste, a request to the sous-chef, a recipe
cooked) is done on the same sounds as on the desk, with Undo."""

import sys as _sys, pathlib as _pathlib; _sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parent))
import isolated  # noqa: E402,F401  (a data folder of its own; no way to the real unit, driver or Codex)
import hidden_tk  # noqa: E402,F401  (keeps every window off the screen)
import unittest
from unittest import mock

from lab import knowledge
from lab.kitchen import larder, screen
from lab.sound import catalog, words
from lab.sound.chain import Block, substituted
from lab.sound.sounds import Sound

from support import (DEFAULT_SIZE, DELAY, HIWATT, PLEXI, SMALLEST_SIZE, V30, DeskCase, chain, inside,
                     wide_children)

COMPRESSOR = next(model.id for model in catalog.models() if model.category == "Compressor")


class LarderTest(unittest.TestCase):
    def test_a_chain_is_laid_out_by_course_in_its_own_order(self):
        laid = larder.plate(chain(COMPRESSOR, PLEXI, V30, DELAY))
        self.assertEqual({course: [block.model for _, _, block in found] for course, found in laid.items()},
                         {"Base": [PLEXI, V30], "Seasoning": [COMPRESSOR], "Garnish": [DELAY]})

    def test_a_dish_has_the_tastes_of_the_knobs_its_chain_has_in_the_kitchens_order(self):
        self.assertEqual(larder.tastes(["space", "drive", "tightness"]), [("drive", "Heat"), ("space", "Aroma")])

    def test_a_substitute_carries_the_controls_both_models_name_alike_and_keeps_the_switching(self):
        old = chain(PLEXI, **{str(PLEXI): {"GAIN": 7, "PRESENCE": 3}}).block(0, 0)
        old = Block(old.model, old.params, True, ((0, 1, 0., 1.),), ((1, "primary", False),))
        new = substituted(old, HIWATT)
        self.assertEqual(new.model, HIWATT)
        self.assertAlmostEqual(new.display(catalog.model(HIWATT).index("GAIN")), 7, places=3)
        self.assertAlmostEqual(new.display(catalog.model(HIWATT).index("PRESENCE")), 3, places=3)
        self.assertIsNone(new.get(catalog.model(HIWATT).index("MASTER")))     # nothing like it: left to the unit
        self.assertEqual((new.bypass, new.expression, new.stomp), (True, (), ((1, "primary", False),)))

    def test_substitutes_are_the_same_kind_usable_here_with_those_that_go_with_the_dish_first(self):
        dish = chain(PLEXI, V30)
        amp = dish.block(0, 0)
        found = larder.substitutes(amp, dish)
        self.assertTrue(found)
        self.assertTrue(all(model.category == "Guitar Amplifier" and model.id != PLEXI for model, _ in found))
        reasons = [bool(why) for _, why in found]
        self.assertEqual(reasons, sorted(reasons, reverse=True))
        locked = frozenset({found[0][0].id})
        with mock.patch.object(knowledge, "locked", lambda: locked):
            self.assertNotIn(found[0][0].id, [model.id for model, _ in larder.substitutes(amp, dish)])

    def test_a_file_of_the_players_is_never_offered_a_substitute(self):
        loader = Block(catalog.IR_LOADER)
        self.assertEqual(larder.substitutes(loader, chain(PLEXI)), [])

    def test_only_what_the_chain_has_a_remedy_for_is_offered_as_too_much(self):
        for _, remark in larder.COMPLAINTS:
            self.assertIsNotNone(words.read(remark), remark)        # every remark is one the reader knows
        offered = dict(larder.complaints(["drive", "brightness"]))
        self.assertIn("hot", offered)
        self.assertNotIn("wet", offered)                        # nothing that makes it wet or dry
        self.assertEqual(larder.complaints([]), [])

    def test_a_dish_is_written_as_a_recipe_in_its_chains_order_with_the_amounts_stated(self):
        dish = Sound("Crunch", chain(PLEXI, V30, DELAY, **{str(PLEXI): {"GAIN": 7}}), {"kind": "designed"},
                     knobs={"drive": .4, "body": -.2})
        method, seasoned = larder.written(dish)
        self.assertEqual([block.model for block, _, _ in method], [PLEXI, V30, DELAY])
        self.assertIn("GAIN 7", method[0][1])
        self.assertEqual(seasoned, [("Heat", .4), ("Richness", -.2)])

    def test_preparations_are_named_once_each_with_settings(self):
        ways = larder.preparations(PLEXI)
        self.assertTrue(ways)
        names = [name.casefold() for name, _ in ways]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(settings for _, settings in ways))


class KitchenTest(DeskCase):
    def setUp(self):
        super().setUp()
        self.put("a", Sound("Clean", chain(HIWATT, V30), {"kind": "designed"}))
        self.put("b", Sound("Plexi", chain(PLEXI, V30, DELAY), {"kind": "designed"}))

    def cook(self):
        kitchen = self.desk.cook()
        self.pump()
        return kitchen

    def test_it_takes_the_place_of_everything_below_the_top_row_and_fits_at_either_size(self):
        desk = self.desk
        desk.toggle("Shape")
        kitchen = self.cook()
        for size in (DEFAULT_SIZE, SMALLEST_SIZE):
            self.resize(size)
            self.assertTrue(desk.kitchen_on)
            for gone in (desk.body, desk.names, desk.tray, desk.request, desk.line):
                self.assertFalse(gone.winfo_ismapped(), (size, gone))
            for stays in (desk.learn_symbol, desk.kitchen_symbol, desk.chooser):
                self.assertTrue(stays.winfo_ismapped(), size)
            self.assertEqual(kitchen.frame.winfo_width(), size[0])        # light from edge to edge
            self.assertEqual(kitchen.frame.cget("bg"), screen.WALL)
            self.assertEqual(wide_children(kitchen.frame, kitchen.frame.winfo_width()), [], size)
            for part in (kitchen.frame, kitchen.ask_line, kitchen.card_place, *kitchen.transport.values()):
                self.assertTrue(part.winfo_ismapped() and inside(part, self.root), (size, part))
        self.resize(DEFAULT_SIZE)
        self.studio.say("Something the studio says.")
        self.assertEqual(kitchen.line.cget("text"), "Something the studio says.")
        self.assertEqual(self.desk.kitchen_glyph.cget("fg"), "#c9b2ff")     # the symbol is lit

    def test_the_desk_comes_back_as_it_was_and_learning_and_the_kitchen_take_turns(self):
        desk = self.desk
        desk.toggle("Shape")
        kitchen = self.cook()
        desk.kitchen_glyph.event_generate("<ButtonRelease-1>")
        self.root.update()
        self.assertFalse(desk.kitchen_on or kitchen.frame.winfo_ismapped())
        self.assertEqual(desk.panel, "Shape")
        for back in (desk.body, desk.names, desk.tray, desk.tiles["a"][0], desk.request):
            self.assertTrue(back.winfo_ismapped(), back)
        self.assertEqual((int(str(desk.page.cget("padx"))), int(str(desk.page.cget("pady")))), (20, 16))
        self.assertEqual(desk.body.winfo_rootx() - self.root.winfo_rootx(), 20)     # the desk's margins are back
        self.cook()
        self.learn()
        self.assertTrue(desk.learning_on)
        self.assertFalse(desk.kitchen_on or kitchen.frame.winfo_ismapped())
        self.assertIs(desk.cook(), kitchen)                 # the same kitchen, and learning is put away
        self.assertFalse(desk.learning_on or desk.learning.frame.winfo_ismapped())

    def test_it_opens_again_at_the_next_start_until_the_desk_is_chosen(self):
        self.cook()
        self.assertTrue(self.studio.desk_session.get("kitchen"))
        self.desk.leave_kitchen()
        self.assertFalse(self.studio.desk_session.get("kitchen"))
        self.cook()
        self.studio.remember()
        self.open()
        self.assertTrue(self.desk.kitchen_on)

    def test_the_dish_is_the_chosen_plate_laid_out_by_course(self):
        kitchen = self.cook()
        self.assertEqual(self.studio.state.side, "b")
        texts = self.texts(kitchen.dish)
        for word in ("Base", "Seasoning", "Garnish", "Brit Plexi 50 Normal", "Digital Delay (ST)"):
            self.assertIn(word, texts)
        kitchen.plates["a"][2].event_generate("<ButtonRelease-1>")
        self.pump()
        self.assertEqual(self.studio.state.side, "a")
        self.assertIn("Watt D103 Normal", self.texts(kitchen.dish))
        self.assertNotIn("Digital Delay (ST)", self.texts(kitchen.dish))

    def test_the_three_courses_stand_side_by_side_and_an_empty_one_keeps_its_place(self):
        kitchen = self.cook()
        for size in (DEFAULT_SIZE, SMALLEST_SIZE):
            self.resize(size)
            panels = [kitchen.courses[course] for course in larder.COURSES]
            self.assertEqual(len({panel.winfo_rooty() for panel in panels}), 1, size)
            lefts = [panel.winfo_rootx() for panel in panels]
            self.assertEqual(lefts, sorted(lefts), size)
            widths = [panel.winfo_width() for panel in panels]
            self.assertLessEqual(max(widths) - min(widths), 1, size)        # the same, but for rounding
            for name in kitchen.names:                  # every name inside its course
                self.assertTrue(inside(name, name.master.master), (size, name.cget("text")))

    def test_a_taste_shows_its_position_by_its_handle_and_says_it_with_the_desks_name_on_hover(self):
        from lab.desk.knob_track import KnobTrack

        kitchen = self.cook()
        tracks = [child for child in self.all_children(kitchen.dish) if isinstance(child, KnobTrack)]
        self.assertTrue(tracks)
        self.assertTrue(all(not track.find_withtag("figures") for track in tracks))
        tracks[0].event_generate("<Enter>")
        self.root.update()
        said = [child.cget("text") for child in self.root.winfo_children() if child.winfo_class() == "Label"]
        tracks[0].event_generate("<Leave>")
        self.assertEqual(said, ["Heat +0.00 · Distortion on the desk"])

    def test_an_empty_plate_says_where_a_dish_comes_from(self):
        kitchen = self.cook()
        self.studio.set(a=None, side="a")
        self.pump()
        self.assertIn("Ask the sous-chef below, or prep something from the cookbook.", self.texts(kitchen.dish))

    def test_a_substitute_from_the_card_replaces_the_ingredient_on_the_desk_and_undo_takes_it_back(self):
        kitchen = self.cook()
        before = self.studio.sound("b")
        kitchen.pick(0, 0)
        self.root.update()
        self.assertIn("Substitutes", self.texts(kitchen.card_place))
        model = larder.substitutes(before.chain.block(0, 0), before.chain)[0][0]
        self.studio.substitute(0, 0, model.id)
        self.pump()
        after = self.studio.sound("b")
        self.assertEqual(after.chain.block(0, 0).model, model.id)
        self.assertEqual(after.parent, before.id)
        self.assertEqual(kitchen.picked, ("b", 0, 0))          # the card stays on the place, now the new ingredient
        self.assertIn(model.name, self.texts(kitchen.card_place))
        self.studio.undo()
        self.pump()
        self.assertEqual(self.studio.sound("b").id, before.id)

    def test_a_substitute_with_no_room_on_the_unit_is_refused_and_said(self):
        self.cook()
        before = self.studio.state.b
        with mock.patch.object(knowledge, "weigh", lambda models: knowledge.Load(False, models[0])):
            self.studio.substitute(0, 0, HIWATT)
        self.assertEqual(self.studio.state.b, before)
        self.assertEqual(self.studio.state.status_kind, "fault")
        self.assertIn("No room", self.studio.state.status)

    def test_an_ingredient_is_left_out_and_put_back(self):
        kitchen = self.cook()
        kitchen.pick(0, 2)
        self.root.update()
        leave = next(child for child in self.all_children(kitchen.card_place)
                     if hasattr(child, "words") and child.words.cget("text") == "Leave it out")
        leave.words.event_generate("<ButtonRelease-1>")
        self.pump()
        self.assertIs(self.studio.sound("b").chain.block(0, 2).bypass, True)
        self.assertIn("Put it back in", self.texts(kitchen.card_place))
        self.studio.switch_block(0, 2)
        self.pump()
        self.assertIs(self.studio.sound("b").chain.block(0, 2).bypass, False)

    def test_a_preparation_sets_the_ingredients_controls(self):
        self.cook()
        name, settings = larder.preparations(PLEXI)[0]
        self.studio.set_block(0, 0, settings, name)
        self.pump()
        block = self.studio.sound("b").chain.block(0, 0)
        for control, value in settings.items():
            try:
                index = block.info.index(control)
            except KeyError:
                continue
            self.assertAlmostEqual(block.display(index), value, places=2)
        self.assertEqual(self.studio.state.status, f"Brit Plexi 50 Normal: {name}.")

    def test_a_taste_turns_the_knob_the_desk_shows(self):
        kitchen = self.cook()
        kitchen.turned("drive", .4)
        self.pump()
        self.assertEqual(self.studio.sound("b").knobs.get("drive"), .4)

    def test_what_the_sous_chef_is_asked_and_a_recipe_prepped_are_requests_like_the_ask_line(self):
        kitchen = self.cook()
        with mock.patch.object(self.studio, "ask") as asked:
            kitchen.ask_line.insert(0, "something warm")
            kitchen.ask()
            target = larder.cookbook()[0]["target"]
            kitchen.open_recipe(target)
            self.root.update()
            cook = next(child for child in self.all_children(kitchen.card_place)
                        if child.winfo_class() == "Button" and child.cget("text") == "Prep it")
            cook.invoke()
        self.assertEqual([call.args[0] for call in asked.call_args_list], ["something warm", target])
        self.assertEqual(kitchen.ask_line.get(), "")

    def test_what_the_chef_tastes_too_much_of_is_said_as_the_remark_and_only_what_it_can_remedy_is_offered(self):
        kitchen = self.cook()
        offered = [found.words.cget("text") for found in kitchen.complaint_chips]
        self.assertEqual(offered, [complaint for complaint, _ in larder.complaints(self.studio.available())])
        self.assertIn("hot", offered)
        before = self.studio.sound("b").knobs.get("drive", 0.)
        hot = next(found for found in kitchen.complaint_chips if found.words.cget("text") == "hot")
        hot.words.event_generate("<ButtonRelease-1>")
        self.pump()
        self.assertLess(self.studio.sound("b").knobs.get("drive", 0.), before)

    def test_this_dish_is_its_recipe_and_the_heart_puts_it_among_your_recipes_to_cook_again(self):
        kitchen = self.cook()
        kitchen.open_page("This dish")
        self.root.update()
        texts = self.texts(kitchen.card_place)
        for word in ("Method", "Brit Plexi 50 Normal", "Digital Delay (ST)", "Keep in your recipes"):
            self.assertIn(word, texts)
        keep = next(child for child in self.all_children(kitchen.card_place)
                    if hasattr(child, "words") and child.words.cget("text") == "Keep in your recipes")
        keep.words.event_generate("<ButtonRelease-1>")
        self.pump()
        self.assertIn("keeper", self.studio.sound("b").marks)
        self.assertIn("Kept in your recipes", self.texts(kitchen.card_place))
        kept = self.studio.state.b
        kitchen.open_page("Cookbook")
        self.studio.select("a")
        self.pump()
        texts = self.texts(kitchen.card_place)
        self.assertLess(texts.index("Your recipes"), texts.index("From the book"))
        entry = next(child for child in self.all_children(kitchen.card_place)
                     if child.winfo_class() == "Label" and child.cget("text") == "Plexi"
                     and child.master.master is not kitchen.plates["b"][0])
        entry.event_generate("<ButtonRelease-1>")
        self.pump()
        self.assertEqual(self.studio.state.a, kept)                 # cooked again, on the plate chosen

    def test_ideas_the_chef_asked_for_open_when_they_arrive_and_one_is_put_on_b(self):
        from gallery import a_round

        kitchen = self.cook()
        self.assertEqual(kitchen.page, "Cookbook")
        self.studio.assistant.run = lambda *args, **options: a_round()
        self.studio.ask("A British crunch")
        self.pump()
        self.assertEqual(kitchen.page, "Ideas")
        found = self.studio.round()
        names = [self.studio.store.sound(item["sound"]).name for item in found["candidates"]]
        self.assertIn(f"2   {names[1]}", self.texts(kitchen.card_place))
        second = next(child for child in self.all_children(kitchen.card_place)
                      if child.winfo_class() == "Label" and child.cget("text") == f"2   {names[1]}")
        second.event_generate("<ButtonRelease-1>")
        self.pump()
        self.assertEqual(self.studio.state.b, found["candidates"][1]["sound"])
        kitchen.open_page("Cookbook")
        self.studio.say("something else")
        self.assertEqual(kitchen.page, "Cookbook")                   # the same ideas do not open again

    def all_children(self, widget):
        for child in widget.winfo_children():
            yield child
            yield from self.all_children(child)


if __name__ == "__main__":
    unittest.main()
