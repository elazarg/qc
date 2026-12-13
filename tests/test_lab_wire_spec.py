import isolated  # noqa: F401

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from google.protobuf.descriptor_pb2 import FileDescriptorSet
from qc_mcp import protocol

from lab.qc import descriptors
from lab.qc.wire_spec import decode_rows, recall_reports, schema


class WireSpecTest(unittest.TestCase):
    def test_settings_schema_follows_nested_messages_by_their_wire_numbers(self):
        manifest = schema("4.1")
        command = manifest["commands"][protocol.NAME_TO_CMD["IOSettings"]]
        settings = next(field for field in manifest["messages"][command["message"]] if field["name"] == "settings")
        nested = manifest["messages"][settings["message"]]
        self.assertIn("usb_port", {field["name"] for field in nested})
        self.assertNotIn(protocol.NAME_TO_CMD["RemoteControl"], schema("4.0")["commands"])

    def test_wire_capture_keeps_simultaneous_fragment_streams_separate(self):
        out = protocol.encode_message("Scene", protocol.message_class("Scene", "4.1")(
            action=protocol.ACTION["UPDATE"], request_id=42, selected_scene=2).SerializeToString())
        incoming = protocol.encode_message("RecallPreset", b"\x00" * 180)
        report = protocol.message_to_reports(out)[0]
        chunks = protocol.message_to_reports(incoming, report_id=protocol.REPORT_QC_TO_HOST)
        events = list(decode_rows([[str(index), "10.5", "0x00", data.hex()]
                                   for index, data in enumerate((chunks[0], report, chunks[1]), 1)], "4.1"))
        self.assertEqual([event["direction"] for event in events], ["host-to-qc", "qc-to-host"])
        self.assertEqual(events[0]["request_id"], 42)
        self.assertNotIn("values", events[0])
        self.assertEqual((events[1]["frame"], events[1]["last_frame"]), (1, 3))

    def test_the_update_carries_the_whole_preset_and_leaves_reason_absent(self):
        cls = protocol.message_class("RecallPreset", "4.1")
        preset = cls().preset
        preset.name = "Made up"
        for row in range(4):
            lane = preset.chains.add()
            for col in range(8):
                lane.models.add(hash=row * 8 + col + 1)
        reports = recall_reports(preset, 19)
        self.assertGreater(len(reports), 1)
        reassembler = protocol.Reassembler()
        packet, = [data for report in reports for data in reassembler.feed(report, has_report_id=True)]
        command, body, _ = protocol.decode_message(packet)
        self.assertEqual(command, 15)
        update = cls.FromString(body)
        self.assertEqual((update.action, update.request_id, update.preset), (1, 19, preset))
        self.assertFalse(update.HasField("reason"))
        event, = decode_rows([(i, 0, "0", report.hex()) for i, report in enumerate(reports)], "4.1")
        self.assertEqual((event["chain_count"], event["preset_bytes"]), (4, preset.ByteSize()))
        self.assertNotIn(preset.name, str(event))

    def test_a_single_export_can_be_kept_in_history_without_opening_the_unit(self):
        from lab import cli
        from lab.sound.sounds import Store

        preset = protocol.message_class("RecallPreset", "4.1")().preset
        preset.name = "Local sound"
        preset.chains.add()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.pb"
            path.write_bytes(preset.SerializeToString())
            result = cli.run(cli.parser().parse_args(["qc-api", "preset-file", str(path), "--keep", "--simulated"]))
            self.assertFalse(result["offline_update"]["sent"])
            self.assertEqual(Store(cli.data_folder(True)).sound(result["sound"]).name, preset.name)
            self.assertEqual(path.read_bytes(), preset.SerializeToString())

    def test_wire_capture_ignores_a_partial_report_at_the_start(self):
        data = protocol.message_to_reports(b"x" * 180)[1]
        self.assertEqual(list(decode_rows([["1", "10.5", "0x00", data.hex()]], "4.1")), [])


class EditorSchemaTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.editor = Path(folder.name) / "fake.exe"
        self.trace = self.editor.with_suffix(".jsonl")
        self.output = Path(folder.name) / "reference"
        self.sdk = Path(protocol.descriptor_path("4.1")).read_bytes()
        self.files = FileDescriptorSet.FromString(self.sdk).file

    def make_editor(self, *files):
        self.editor.write_bytes(b"fake\0Preset.proto\0" + b"\0".join(f.SerializeToString() for f in files))

    def test_sender_names_are_deduplicated_and_kept_separate_from_usb_observations(self):
        self.make_editor(*self.files)
        with self.editor.open("ab") as file:
            file.write(b"??copyScene@SceneCopyMessageSender@common@cortex@neural@@QEBAXHH_N@Z@" * 2)
            file.write(b"??other@SceneCopyMessageSender@unrelated@@")
        spec = schema("4.1", editor=self.editor)
        self.assertEqual(spec["source"]["sender_methods"], {"SceneCopy": ["copyScene"]})
        self.assertEqual(spec["summary"]["commands_with_methods"], 1)
        self.assertNotIn("senders", spec)
        self.assertNotIn("traffic", spec)

    def test_the_export_round_trips_both_files_and_indexes_the_command_enum(self):
        self.make_editor(*reversed(self.files))
        result = schema("4.1", editor=self.editor, output=self.output)
        self.assertEqual((self.output / "descriptors.pb").read_bytes(), self.sdk)
        data = (self.output / "wire-spec.json").read_text(encoding="utf-8")
        page = Path(result["reference"]).read_text(encoding="utf-8")
        self.assertIn(data, page)
        self.assertNotIn("<!--SPEC-->", page)
        spec = json.loads(data)
        self.assertTrue(spec["source"]["command_ids_match_sdk"])
        self.assertTrue(spec["source"]["actions_match_sdk"])
        self.assertEqual(spec["summary"]["command_messages"], 72)
        self.assertEqual(spec["summary"]["fields"], 848)
        self.assertEqual(spec["enums"]["cortex_protobuf_v2.CortexMessageType.Enum"]["NumberOfMessageTypes"], 73)
        self.assertNotIn("73", spec["commands"])
        self.assertIsNone(spec["commands"]["0"]["message"])
        with self.assertRaisesRegex(ValueError, "empty folder"):
            schema("4.0", output=self.output)
        self.assertEqual((self.output / "descriptors.pb").read_bytes(), self.sdk)

    def test_optional_fields_maps_and_real_oneofs_have_distinct_encodings(self):
        spec = schema("4.1")
        preset = {f["name"]: f for f in spec["messages"]["BinaryPreset"]}
        self.assertTrue(preset["name"]["optional"])
        self.assertNotIn("oneof", preset["name"])
        flag = preset["stomp_is_momentary"]
        self.assertTrue(flag["map"])
        self.assertIn(flag["message"], spec["map_entries"])
        value = next(f for f in spec["messages"]["ParamValue"] if f["name"] == "float_value")
        self.assertEqual(value["oneof"], "value")

    def test_changed_command_ids_come_from_the_editor_and_cannot_be_joined_to_sdk_traces(self):
        container = next(m for f in self.files for m in f.message_type if m.name == "CortexMessageType")
        scene = next(v for v in container.enum_type[0].value if v.name == "Scene")
        scene.number = 100
        self.make_editor(*self.files)
        spec = schema("4.1", editor=self.editor)
        self.assertEqual(spec["schema"], "editor")
        self.assertFalse(spec["source"]["command_ids_match_sdk"])
        self.assertNotIn(13, spec["commands"])
        self.assertEqual(spec["commands"][100]["name"], "Scene")
        with self.assertRaisesRegex(ValueError, "differs"):
            schema("4.1", editor=self.editor, traces=[self.trace])

    def test_a_missing_or_ambiguous_descriptor_never_falls_back_to_the_sdk(self):
        preset = next(f for f in self.files if f.name == "Preset.proto")
        self.make_editor(preset)
        with self.assertRaisesRegex(ValueError, "ProductionAutomation.proto"):
            schema("4.1", editor=self.editor)
        changed = type(preset).FromString(preset.SerializeToString())
        changed.package = "other"
        self.make_editor(*self.files, changed)
        with self.assertRaisesRegex(ValueError, "Found 2"):
            schema("4.1", editor=self.editor)

    def test_the_decoder_never_uses_a_later_command_name_for_an_earlier_schema(self):
        report, = protocol.message_to_reports(protocol.encode_message("ModelPreset"))
        event, = decode_rows([(1, 0, "0x00", report.hex())], "4.0")
        self.assertIsNone(event["command"])
        self.assertFalse(event["decoded"])
        self.trace.write_text(json.dumps(event), encoding="utf-8")
        self.assertEqual(schema("4.0", traces=[self.trace])["traffic"]["other_ids"], [71])
        with self.assertRaisesRegex(ValueError, "does not match"):
            schema("4.1", traces=[self.trace])

    def test_opaque_and_parseable_unknown_messages_both_show_up_in_coverage(self):
        packets = [protocol.encode_message("Scene", data) for data in (b"\xff", b"\xa0\x06\x01", b"")]
        events = list(decode_rows([(i, 0, "0x00", protocol.message_to_reports(packet)[0].hex())
                                  for i, packet in enumerate(packets)], "4.1"))
        self.assertFalse(events[0]["decoded"])
        self.assertEqual(events[1]["unknown_bytes"], 3)
        self.assertEqual(events[2]["unknown_bytes"], 0)
        self.trace.write_text("\n".join(map(json.dumps, events)), encoding="utf-8-sig")
        traffic = schema("4.1", traces=[self.trace])["traffic"]
        summary = traffic["summary"]
        self.assertEqual((summary["seen"], summary["unseen"], summary["commands_with_fields"]), (1, 71, 0))
        self.assertEqual((summary["opaque"], summary["with_unknown_fields"]), (1, 1))
        self.assertEqual(traffic["commands"][13]["host-to-qc"]["actions"], {"default or absent": 2})

    def test_repeated_nested_fields_count_once_per_message_and_values_stay_private(self):
        preset = protocol.message_class("RecallPreset", "4.1")().preset
        preset.name = "Synthetic private sound"
        for row in range(2):
            preset.chains.add().models.add(hash=row + 1)
        event, = decode_rows([(i, 0, "0", r.hex()) for i, r in enumerate(recall_reports(preset, 1))],
                             "4.1", values=True)
        self.assertIn(preset.name, str(event["values"]))
        event["fields"].append("unrecognized-private-name")
        event["nested_fields"]["private-type"] = ["other"]
        self.trace.write_text(json.dumps(event), encoding="utf-8")
        spec = schema("4.1", traces=[self.trace, self.trace])
        traffic = spec["traffic"]
        self.assertNotIn("private", json.dumps(traffic))
        self.assertEqual(traffic["commands"][15]["host-to-qc"]["actions"], {"UPDATE": 2})
        self.assertEqual(traffic["nested"]["BinaryPreset"]["host-to-qc"]["fields"]["chains"], 2)
        self.assertEqual(sum(row["host-to-qc"]["fields"].get("hash", 0) for row in traffic["nested"].values()), 2)
        self.assertGreater(traffic["summary"]["observed_fields"], traffic["summary"]["observed_root_fields"])

    def test_invalid_events_explain_where_to_look_without_showing_the_line(self):
        self.trace.write_text('\n{"private": "some value"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "line 2 of fake.jsonl"):
            schema("4.1", traces=[self.trace])


class SenderMapTest(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch

        # Use the SDK descriptors in memory. No installed executable or USB device is needed.
        files = descriptors._bundled("4.1")
        source = {"sha256": descriptors.CONTROL_4_1_0, "sender_methods": {}}
        with patch.object(descriptors, "extract", return_value=(files, source)):
            self.spec = schema("4.1", editor="synthetic")
        self.senders = self.spec["senders"]

    def test_every_sender_path_resolves_against_the_matching_command(self):
        self.assertEqual(self.spec["summary"]["mapped_senders"], 163)
        self.assertEqual(len({entry["command_id"] for entry in self.senders.values()}), 41)
        for key, entry in self.senders.items():
            with self.subTest(method=key):
                command = self.spec["commands"][entry["command_id"]]
                self.assertEqual(command["name"], key.split(".")[0])
                fields = self.spec["messages"][command["message"]]
                self.assertEqual(bool(entry["actions"]), any(f["name"] == "action" for f in fields))
                self.assertLessEqual(set(entry["actions"]), self.spec["transport"]["actions"].keys())
                self.assertGreater(int(entry["sender_rva"], 16), 0)
                self.assertGreater(int(entry["writer_rva"], 16), 0)
                self.assertTrue(entry["fields"])
                for path, tags in entry["fields"].items():
                    current = fields
                    names = []
                    for tag in tags:
                        field = next(f for f in current if f["id"] == tag)
                        names.append(field["name"])
                        current = self.spec["messages"].get(field.get("message"))
                    self.assertEqual(".".join(names), path)

    def test_scene_swap_is_an_update_and_the_file_swap_is_a_distinct_action(self):
        copy = self.senders["SceneCopy.copyScene"]
        self.assertEqual(copy["actions"], ["UPDATE"])
        self.assertEqual(copy["fields"], {"from_index": [3], "to_index": [4], "is_swap": [5]})
        self.assertEqual(self.senders["File.swapUserFiles"]["actions"], ["SWAP"])
        self.assertEqual(self.senders["File.copyUserFiles"]["fields"]["folder.files.key"], [4, 7, 1])
        self.assertEqual(self.senders["File.copyUserFiles"]["fields"]["to_folder.files.index"], [5, 7, 2])

    def test_the_plugin_and_ir_payloads_are_separate_from_a_user_save(self):
        plugin = self.senders["File.modifyPluginPreset"]
        self.assertEqual(plugin["actions"], ["CREATE"])
        self.assertEqual(plugin["fields"]["preset_payload"], [8])
        self.assertEqual(self.senders["File.addLocalImpulseResponse"]["fields"]["ir_payload"], [7])
        self.assertNotIn("preset_payload", self.senders["File.addUserFile"]["fields"])

    def test_a_shared_builder_and_a_command_without_action_are_unambiguous(self):
        self.assertEqual(self.senders["DefaultParameters.getParametersMessageBuilder"]["actions"],
                         ["CREATE", "UPDATE"])
        self.assertEqual(self.senders["GridMove.moveModels"]["actions"], [])
        self.assertNotIn("senders", schema("4.1"))
        self.assertNotIn("senders", schema("4.0"))
