import isolated  # noqa: F401
import hidden_tk  # noqa: F401

from copy import deepcopy
from threading import Event
from unittest import mock

from qc_mcp.transport import QCError

from lab import cli
from lab.qc import discovery, native
from lab.qc.device import Device
from lab.qc.rig import held_silent
from lab.qc.sim import MY_PRESETS
from lab.qc.slots import BUILD, BUILD_NAME, NotOurs
from lab.qc.unit import Mismatch, Moved, Refused, Stopped
from lab.sound import catalog
from lab.sound.chain import Chain, from_preset
from lab.sound.sounds import Store
from support import EngineCase


class NativeGridTest(EngineCase):
    def setUp(self):
        super().setUp()
        self.folder = self.slots.folder
        self.device.save_slot(MY_PRESETS, BUILD["position"], BUILD_NAME, [(1001, {}), (1001, {})])
        self.original = self.device.get_current_preset()
        self.preset = self.device._preset("Export", [(catalog.GAIN_BLOCK, {})])
        self.preset.modified_version.append("4.1.1")
        self.preset.layout_code_1.append(1)
        self.preset.layout_code_2.append(0)
        for r, lane in enumerate(self.preset.chains):
            if r in (1, 3):
                for field in ("mixer", "splitter", "split_control_points"):
                    lane.ClearField(field)
            for param in lane.output_control[0].params:
                param.param_values.extend([param.param_values[0]] * 7)
        self.preset.scene_labels[1] = "Lead"
        gain = self.preset.chains[0].models[0].params[0]
        gain.scene_mode = True
        gain.param_values[1].float_value = .25
        self.preset.stomp_mode_assignments.add(row=0, column=0, stomp_index=2)
        self.preset.stomp_is_momentary[2] = True
        self.preset.author_name = "Elsewhere"
        self.preset.midi_messages.add(type=1)
        self.chain = from_preset(self.preset)
        self.device.log.clear()

    def writes(self):
        return [name for name, _ in self.device.log]

    def test_kept_file_replaces_the_grid_silently_and_only_save_gives_it_a_name(self):
        path = self.folder / "example.pb"
        data = self.preset.SerializeToString()
        path.write_bytes(data)
        with mock.patch.object(cli, "data_folder", return_value=self.folder):
            result = cli.run(cli.parser().parse_args(["qc-api", "preset-file", str(path), "--keep", "--simulated"]))
        self.assertEqual(path.read_bytes(), data)
        self.assertTrue(result["native_grid_kept"])
        self.assertFalse(result["offline_update"]["sent"])
        self.assertEqual(self.device.log, [])
        sound = Store(self.folder).sound(result["sound"])
        self.assertEqual(sound.chain, self.chain)
        saved = deepcopy(self.device.slots[MY_PRESETS, BUILD["position"]])
        self.engine.present("a", sound.chain)
        self.assertEqual(self.writes(), ["recall", "route", "update_working_preset"])
        self.assertTrue(self.device.dirty)
        self.assertEqual(self.device.working.name, "")
        self.assertFalse(self.device.working.author_name or self.device.working.midi_messages)
        self.assertEqual(self.unit.read(), held_silent(self.chain))
        self.assertEqual(self.device.slots[MY_PRESETS, BUILD["position"]], saved)
        _, stored = self.engine.save(sound.chain, "My copy")
        self.assertEqual(stored, self.chain)
        self.assertEqual(self.unit.name(), "My copy")
        self.assertEqual(self.writes().count("save"), 1)
        self.assertEqual(self.writes().count("update_working_preset"), 1)
        self.engine.close()
        self.assertEqual(self.device.working, self.original)

    def test_reading_a_saved_preset_supplies_the_next_build_and_the_cache_still_takes_priority(self):
        self.device.slots[MY_PRESETS, 12] = deepcopy(self.preset)
        held, name = self.engine.read({"folder_key": MY_PRESETS, "position": 12})
        self.assertEqual((held, name), (self.chain, self.preset.name))
        self.engine.rig.ready(held)
        self.assertEqual(self.writes().count("update_working_preset"), 1)
        self.assertNotIn("add", self.writes())
        self.device.log.clear()
        self.engine.rig.ready(held)
        self.assertEqual(self.writes(), ["recall"])
        self.assertEqual(self.device.slots[MY_PRESETS, 12], self.preset)
        self.engine.close()

    def test_distinct_native_controls_survive_storage_and_never_share_a_cache_or_reading(self):
        lane = self.preset.chains[0]
        lane.split_control_points[0].split = 0
        lane.split_control_points[0].mix = 4
        lane.combined_splitter.add().params.add().param_values.add().float_value = .4
        other = deepcopy(self.preset)
        other.chains[0].combined_splitter[0].params[0].param_values[0].float_value = .55
        first, second = map(from_preset, (self.preset, other))
        self.assertEqual(first.rows, second.rows)
        self.assertNotEqual(first.slot_key(), second.slot_key())
        self.assertNotEqual(first.audio_key(), second.audio_key())
        self.assertNotEqual(first.digest(), second.digest())
        self.assertEqual(second, Chain.from_record(second.to_record()))
        for grid in (self.preset, other):
            self.assertTrue(native.keep(self.folder, grid))
        for chain, grid in ((second, other), (first, self.preset)):
            self.assertEqual(native.read(self.folder, chain.slot_key()).chains, grid.chains)
        with mock.patch.object(self.device, "get_current_preset", side_effect=[self.preset, other]):
            a, b = [discovery.snapshot(self.device).record() for _ in range(2)]
        self.assertNotEqual(a["revision"], b["revision"])
        self.engine.present("a", first)
        self.engine.present("a", second, revision=True)
        self.assertEqual(self.writes().count("update_working_preset"), 2)
        self.assertEqual(self.device.working.chains[0].combined_splitter, other.chains[0].combined_splitter)

    def test_sidechains_still_distinguish_partial_grid_reads_without_layout_codes(self):
        left = deepcopy(self.original)
        right = deepcopy(left)
        left.chains[0].models[0].sidechain_sink_flag = True
        right.chains[0].models[0].sidechain_source_flag = True
        first, second = from_preset(left), from_preset(right)
        self.assertEqual(first.rows, second.rows)
        self.assertTrue(first.native_only and second.native_only)
        self.assertNotEqual(first.audio_key(), second.audio_key())
        self.assertNotEqual(first.digest(), second.digest())
        self.assertNotEqual(first.slot_key(), second.slot_key())

    def test_an_active_combined_splitter_cannot_silently_fall_back_to_an_ordinary_build(self):
        lane = self.preset.chains[0]
        lane.split_control_points[0].split = 0
        lane.split_control_points[0].mix = 4
        lane.combined_splitter.add().params.add().param_values.add().float_value = .4
        chain = from_preset(self.preset)
        self.assertTrue(chain.native_only)
        self.assertEqual(Chain.from_record(chain.to_record()), chain)
        with self.assertRaisesRegex(Refused, "original grid"):
            self.engine.rig.build(chain)
        self.assertEqual(self.device.log, [])
        self.assertTrue(native.keep(self.folder, self.preset))
        self.assertEqual(self.engine.show(chain, None), "recall")
        self.assertIn("update_working_preset", self.writes())
        self.assertTrue(self.device.working.chains[0].combined_splitter)

    def test_a_cache_entry_with_different_invisible_controls_is_left_alone(self):
        self.assertTrue(native.keep(self.folder, self.preset))
        slot, _ = self.engine.rig.ready(self.chain)
        old = self.device.slots[slot["folder_key"], slot["position"]]
        old.chains[0].input_control.add().hash = 1234
        new_slot, _ = self.engine.rig.ready(self.chain)
        self.assertFalse(self.engine.rig.recalled)
        self.assertNotEqual(new_slot, slot)
        self.assertEqual(self.device.slots[slot["folder_key"], slot["position"]], old)
        self.assertFalse(self.device.working.chains[0].input_control)

    def test_a_saved_grid_that_lost_a_hidden_control_is_not_verified(self):
        self.assertTrue(native.keep(self.folder, self.preset))
        write = self.device.write_preset_file

        def altered(folder, position, name):
            write(folder, position, name)
            self.device.slots[folder, position].chains[0].input_control.add().hash = 1234

        with mock.patch.object(self.device, "write_preset_file", altered), \
                self.assertRaisesRegex(RuntimeError, "native grid changed"):
            self.engine.save(self.chain, "Rehearsal")

    def test_edited_sound_other_firmware_and_empty_build_slot_use_ordinary_writes(self):
        self.assertTrue(native.keep(self.folder, self.preset))
        self.engine.rig.build(self.chain.with_block(0, 0, self.chain.block(0, 0).set(0, .4)), store=False)
        self.unit.firmware = "4.0.0"
        self.engine.rig.build(self.chain, store=False)
        self.unit.firmware = "4.1.1"
        del self.device.slots[MY_PRESETS, BUILD["position"]]
        self.engine.rig.build(self.chain, store=False)
        self.assertNotIn("update_working_preset", self.writes())
        self.assertEqual(self.writes().count("add"), 3)

    def test_incomplete_grid_and_unsafe_inactive_levels_do_not_reach_the_loader(self):
        for change in ("short", "level", "missing", "version", "unknown"):
            with self.subTest(change=change):
                preset = deepcopy(self.preset)
                if change == "short":
                    del preset.chains[2].models[-1]
                elif change == "level":
                    preset.chains[3].output_control[0].params[0].param_values[7].float_value = 1.
                elif change == "missing":
                    del preset.bypass[1].colBypass[0].sceneBypass[-1]
                elif change == "version":
                    preset.modified_version[0] = "4.0.1"
                else:
                    preset.chains[0].models[0].hash = 999999
                self.assertFalse(native.keep(self.folder, preset))
                self.assertIsNone(native.on_build(preset, self.original, held_silent(from_preset(preset))))

    def test_an_unreadable_native_copy_is_left_intact_and_a_normal_build_still_works(self):
        self.assertTrue(native.keep(self.folder, self.preset))
        path, = (self.folder / "grids").glob("*.pb")
        path.write_bytes(b"broken")
        self.assertFalse(native.keep(self.folder, self.preset))
        self.engine.rig.build(self.chain, store=False)
        self.assertEqual(path.read_bytes(), b"broken")
        self.assertIn("add", self.writes())
        self.assertNotIn("update_working_preset", self.writes())

    def test_a_player_preset_in_the_build_slot_is_left_alone(self):
        self.assertTrue(native.keep(self.folder, self.preset))
        self.device.save_slot(MY_PRESETS, BUILD["position"], "Mine too", [])
        with self.assertRaises(NotOurs):
            self.engine.rig.build(self.chain)
        self.assertEqual(self.device.log, [])

    def test_a_build_slot_renamed_after_the_directory_read_stops_both_build_paths(self):
        self.assertTrue(native.keep(self.folder, self.preset))
        recall = self.device.recall

        def changed(**options):
            self.device.save_slot(MY_PRESETS, BUILD["position"], "Just saved", [(1001, {})])
            recall(**options)

        with mock.patch.object(self.device, "recall", changed):
            with self.assertRaises(Moved):
                self.engine.rig.build(self.chain)
        self.assertEqual(self.writes(), ["recall"])

    def test_selection_or_cancellation_after_disconnection_prevents_the_update(self):
        self.assertTrue(native.keep(self.folder, self.preset))
        stop = Event()
        route = self.device.set_routing

        def interrupt(*args, **kwargs):
            route(*args, **kwargs)
            if stop.is_set():
                self.device.player_selects(MY_PRESETS, 5)
            else:
                stop.set()

        with mock.patch.object(self.device, "set_routing", interrupt):
            with self.assertRaises(Stopped):
                self.engine.rig.build(self.chain, stop=stop)
            with self.assertRaises(Moved):
                self.engine.rig.build(self.chain)
        self.assertEqual(self.device.working, self.original)
        self.assertNotIn("update_working_preset", self.writes())

    def test_a_matched_reply_without_an_exact_readback_never_connects_or_saves(self):
        self.assertTrue(native.keep(self.folder, self.preset))
        real = self.device.update_working_preset

        def altered(preset):
            real(preset)
            self.device.working.layout_code_1[0] += 1

        with mock.patch.object(self.device, "update_working_preset", altered):
            with self.assertRaises(Mismatch):
                self.engine.save(self.chain, "Unsafe")
        self.assertEqual(self.writes(), ["recall", "route", "update_working_preset"])
        self.assertTrue(all(not lane.in_portid for lane in self.device.working.chains))

    def test_the_transport_rejects_an_unrelated_acknowledgement_and_omits_reason(self):
        transport = mock.Mock(spec=["request", "next_request_id"])
        transport.next_request_id.return_value = 24
        transport.request.return_value = (15, mock.Mock(request_id=23), b"")
        with self.assertRaises(QCError):
            Device(transport).update_working_preset(self.preset)
        name, message = transport.request.call_args.args
        self.assertEqual((name, message.action, message.request_id, message.preset),
                         ("RecallPreset", 1, 24, self.preset))
        self.assertFalse(message.HasField("reason"))
