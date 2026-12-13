import isolated  # noqa: F401

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from qc_mcp import protocol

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

    def test_the_candidate_update_carries_the_whole_preset_and_leaves_reason_absent(self):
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
