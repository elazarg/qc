import isolated  # noqa: F401
import hidden_tk  # noqa: F401

from copy import deepcopy
from dataclasses import replace
from threading import Event
from unittest import mock

from lab.qc import assemble
from lab.qc.rig import held_silent
from lab.qc.sim import MY_PRESETS
from lab.qc.slots import BUILD, BUILD_NAME
from lab.qc.unit import Mismatch, Moved, Refused, Stopped
from lab.sound import catalog
from lab.sound.chain import Block, Chain, Row, differences
from support import EngineCase, PLEXI, V30, one_row


def design():
    amp = Block(PLEXI, ((0, (.2, .3, .4, .5, .6, .7, .8, .9)), (2, .41)), stomp=((2, "primary", False),))
    cab = Block(V30, bypass=(False, True, False, False, True, False, False, True))
    return Chain((Row((amp, None, cab), inlet=1, outlet=19),), ("Clean", "Lead"))


class AssemblyTest(EngineCase):
    def setUp(self):
        super().setUp()
        self.folder = self.slots.folder
        self.saved = self.device._preset(BUILD_NAME, [(PLEXI, {0: 9.}), (1001, {})])
        self.saved.modified_version.append("4.1.1")
        self.saved.layout_code_1.append(3)
        self.saved.layout_code_2.append(0)
        for r, lane in enumerate(self.saved.chains):
            if r in (1, 3):
                for field in ("mixer", "splitter", "split_control_points"):
                    lane.ClearField(field)
            for param in lane.output_control[0].params:
                param.param_values.extend([param.param_values[0]] * 7)
        self.device.slots[MY_PRESETS, BUILD["position"]] = self.saved
        self.device.log.clear()
        self.rig = self.engine.rig
        fill = self.device._fill

        def factory(cell, model):
            fill(cell, model)
            if model == V30:
                for entry in cell.params[1].param_values:
                    entry.string_value = "Factory mic"
                for entry in cell.params[2].param_values:
                    entry.float_value = .67
            if model == PLEXI:
                for entry in cell.params[0].param_values:
                    entry.float_value = .35

        self.device._fill = factory

    def writes(self):
        return [name for name, _ in self.device.log]

    def test_first_build_learns_only_fresh_defaults_then_a_different_design_loads_in_one_update(self):
        _, held = self.rig.build(design(), store=False)
        self.assertEqual(differences(held, held_silent(design())), [])
        self.assertEqual(self.writes().count("add"), 2)
        self.assertEqual(self.writes().count("update_working_preset"), 1)
        self.assertNotIn("param", self.writes())
        self.assertEqual(held.block(0, 2).get(1), "Factory mic")
        self.assertEqual(held.block(0, 0).stomp, ((2, "primary", False),))
        self.device.log.clear()
        other = Chain((Row(), Row(), Row((None, Block(PLEXI), Block(V30)), inlet=1, outlet=19)))
        _, actual = self.rig.build(other, store=False)
        self.assertEqual(self.writes(), ["recall", "route", "update_working_preset"])
        self.assertEqual(differences(actual, held_silent(other)), [])
        self.assertEqual(actual, self.unit.read())
        self.assertEqual(actual.labels, ("",) * 8)
        self.assertAlmostEqual(actual.block(2, 1).get(0), .35)
        self.assertAlmostEqual(actual.block(2, 2).get(2), .67)
        self.assertEqual(actual.block(2, 2).get(1), "Factory mic")
        self.assertEqual(actual.block(2, 1).stomp, ())
        self.assertEqual((self.device.working.layout_code_1[0], self.device.working.layout_code_2[0]), (0, 3))
        self.assertEqual(self.device.slots[MY_PRESETS, BUILD["position"]], self.saved)

    def test_short_first_build_finishes_with_ordinary_edits_and_reuses_the_defaults_next_time(self):
        self.rig.build(one_row(PLEXI), store=False)
        self.assertIn("add", self.writes())
        self.assertNotIn("update_working_preset", self.writes())
        self.device.log.clear()
        self.rig.build(one_row(PLEXI, output=((0, (.3, .4) * 4),)), store=False)
        self.assertIn("update_working_preset", self.writes())
        self.assertNotIn("add", self.writes())
        self.assertAlmostEqual(dict(self.unit.read().rows[0].output)[0][1], .4)

    def test_build_diagnostics_explain_a_missing_layout_and_show_when_its_record_is_reused(self):
        with mock.patch("lab.qc.trace.event") as event:
            self.rig.build(design(), store=False)
            self.rig.build(design(), store=False)
        self.assertEqual(event.call_args_list, [
            mock.call(self.device, "build", path="generated after placement", reasons=["row layout unavailable"]),
            mock.call(self.device, "build", path="generated", reasons=[]),
        ])

    def test_a_damaged_default_is_ignored_without_replacing_the_file(self):
        self.rig.build(design(), store=False)
        path = next(self.folder.rglob("*.model"))
        data = path.read_bytes()
        damaged = data[:-1] + bytes([data[-1] ^ 1])
        path.write_bytes(damaged)
        self.device.log.clear()
        self.rig.build(design(), store=False)
        self.assertIn("add", self.writes())
        self.assertEqual(path.read_bytes(), damaged)

    def test_two_known_rows_can_make_a_new_design_without_placing_any_blocks(self):
        self.rig.build(design(), store=False)
        self.saved.layout_code_1[0] = 1
        self.rig.build(one_row(V30), store=False)
        self.device.log.clear()
        other = design().with_row(2, Row((Block(V30),), inlet=1, outlet=19))
        _, held = self.rig.build(other, store=False)
        self.assertEqual(differences(held, held_silent(other)), [])
        self.assertEqual(self.writes(), ["recall", "route", "update_working_preset"])
        self.assertEqual((self.device.working.layout_code_1[0], self.device.working.layout_code_2[0]), (3, 1))

    def test_a_block_that_stayed_after_deletion_cannot_supply_an_edited_default(self):
        with mock.patch.object(self.device, "delete_block", return_value=None):
            with self.assertRaises(Mismatch):
                self.rig.build(design())
        self.assertNotIn("add", self.writes())
        self.assertNotIn("update_working_preset", self.writes())
        self.assertEqual(list(self.folder.rglob("*.model")), [])

    def test_a_missing_or_refused_block_never_becomes_a_default(self):
        self.device.refuse = lambda grid, model: model == V30
        with self.assertRaises(Refused):
            self.rig.build(design())
        self.assertNotIn("update_working_preset", self.writes())
        self.assertEqual(list(self.folder.rglob("*.model")), [])

    def test_cancellation_or_a_changed_selection_during_learning_prevents_the_upload(self):
        stop = Event()
        add = self.device.add_block

        def interrupted(*args, **kwargs):
            add(*args, **kwargs)
            if stop.is_set():
                self.device.player_selects(MY_PRESETS, 5)
            else:
                stop.set()

        with mock.patch.object(self.device, "add_block", interrupted):
            with self.assertRaises(Stopped):
                self.rig.build(design(), stop=stop)
            with self.assertRaises(Moved):
                self.rig.build(design())
        self.assertNotIn("update_working_preset", self.writes())
        self.assertNotIn("save", self.writes())
        self.assertEqual(list(self.folder.rglob("*.model")), [])

    def test_a_dropped_scene_value_after_a_generated_update_stops_before_connection_or_save(self):
        send = self.device.update_working_preset

        def altered(grid):
            send(grid)
            self.device.working.chains[0].models[0].params[0].param_values[-1].float_value = 0.

        with mock.patch.object(self.device, "update_working_preset", altered):
            with self.assertRaises(Mismatch):
                self.engine.save(design(), "Unconfirmed")
        self.assertTrue(all(row.in_portid == 0 for row in self.device.working.chains))
        self.assertEqual(self.writes()[-1], "update_working_preset")

    def test_a_generated_grid_keeps_its_full_defaults_through_save_and_recall(self):
        self.rig.build(design(), store=False)
        self.device.log.clear()
        _, result = self.engine.save(design(), "Two scenes")
        self.assertEqual(differences(result, design()), [])
        self.assertAlmostEqual(result.block(0, 2).get(2), .67)
        self.assertEqual(self.writes().count("save"), 1)
        self.assertNotIn("add", self.writes())
        self.assertEqual(self.unit.read(), result)

    def test_unsupported_controls_and_routes_are_never_sent_as_generated_grids(self):
        self.rig.build(design(), store=False)
        base = deepcopy(self.saved)
        good = held_silent(design())
        self.assertIsNotNone(assemble.generate(self.folder, base, good))
        for requested in (design(), good.with_row(0, replace(good.rows[0], split=(0, 3))),
                          good.with_block(0, 0, Block(13002)), good.with_block(0, 0, Block(catalog.IR_LOADER)),
                          good.with_block(0, 0, Block(PLEXI, expression=((0, 1, 0., 1.),))),
                          good.with_block(0, 0, Block(PLEXI).set(0, float("nan"))),
                          good.with_block(0, 2, Block(V30).set(1, "Imported mic")),
                          good.with_row(0, replace(good.rows[0], output=((0, 1.),)))):
            self.assertIsNone(assemble.generate(self.folder, base, requested))
        base.midi_messages.add(type=1)
        self.assertIsNone(assemble.generate(self.folder, base, good))
        self.assertEqual(self.device.slots[MY_PRESETS, BUILD["position"]], self.saved)

    def test_new_order_needs_a_real_placement_even_when_both_models_are_known(self):
        self.rig.build(design(), store=False)
        other = one_row(V30, PLEXI)
        self.assertIsNone(assemble.generate(self.folder, self.saved, held_silent(other)))
        self.device.log.clear()
        self.rig.build(other, store=False)
        self.assertEqual(self.writes().count("add"), 2)
        self.assertIsNotNone(assemble.generate(self.folder, self.saved, held_silent(other)))

    def test_the_recorded_processor_assignment_is_used_verbatim_even_when_the_costs_look_low(self):
        self.saved.layout_code_1[0] = 1
        self.rig.build(design(), store=False)
        other = held_silent(Chain((Row(), Row(), Row((Block(PLEXI), Block(V30))))))
        grid = assemble.generate(self.folder, self.saved, other)
        self.assertEqual((grid.layout_code_1[0], grid.layout_code_2[0]), (0, 1))
        path, = self.folder.rglob("*.layout")
        path.write_bytes(b"truncated")
        self.assertIsNone(assemble.generate(self.folder, self.saved, other))
