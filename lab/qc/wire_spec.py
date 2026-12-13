"""Offline schema and USB trace tools for the Quad Cortex HID protocol."""

import csv
from io import StringIO
import json
from pathlib import Path
import subprocess

from google.protobuf.json_format import MessageToDict
from google.protobuf.message import DecodeError
from qc_mcp import protocol

from lab.qc import descriptors


FIELDS = ("frame.number", "frame.time_epoch", "usb.endpoint_address", "usb.capdata", "usb.data_fragment",
          "usbhid.data", "usbhid.data.vendor", "usbhid.data.unknown")


def schema(version, *, editor=None, traces=(), output=None):
    """Describe the QC message files, including declarations outside the command traversal."""
    spec, files = descriptors.inventory(version, editor)
    spec["transport"] = {"host_report_id": protocol.REPORT_HOST_TO_QC,
                         "device_report_id": protocol.REPORT_QC_TO_HOST,
                         "bytes_per_report": protocol.REPORT_SIZE + 1, "max_chunk_bytes": protocol.CHUNK_MAX,
                         "chunk_flags": {"first": protocol.FLAG_FIRST, "middle": protocol.FLAG_MIDDLE,
                                         "last": protocol.FLAG_LAST, "single": protocol.FLAG_SINGLE},
                         "actions": spec["enums"][protocol.PACKAGE + ".MessageAction.Enum"]}
    if traces:
        if spec["schema"] != version:
            raise ValueError("The editor schema differs from the trace decoder. Export its definitions separately.")
        spec["traffic"] = traffic(spec, traces)
    if output is None:
        return spec
    from lab.sound.sounds import write_whole

    folder = Path(output)
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise ValueError("Choose a new or empty folder for the wire reference.")
    page = Path(__file__).with_name("wire_reference.html").read_text(encoding="utf-8")
    data = json.dumps(spec, indent=2)
    folder.mkdir(parents=True, exist_ok=True)
    write_whole(folder / "descriptors.pb", descriptors.descriptor_set(files))
    write_whole(folder / "wire-spec.json", data)
    write_whole(folder / "index.html", page.replace("<!--SPEC-->", data.replace("<", "\\u003c")))
    source = {k: v for k, v in spec["source"].items() if k != "sender_methods"}
    return {"reference": str((folder / "index.html").resolve()), "source": source,
            **spec["summary"], **spec.get("traffic", {}).get("summary", {})}


def _trace_events(paths):
    """Read saved events, accepting traces made before schema and nested fields were recorded."""
    for path in paths:
        with Path(path).open(encoding="utf-8-sig") as lines:
            for number, line in enumerate(lines, 1):
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                    command = event["command_id"]
                    nested = event.get("nested_fields", {})
                    if (type(command) is not int or not 0 <= command <= 65535 or type(event["decoded"]) is not bool
                            or event["direction"] not in ("host-to-qc", "qc-to-host")
                            or type(event.get("action", 0)) is not int
                            or type(event.get("unknown_bytes", 0)) is not int or event.get("unknown_bytes", 0) < 0
                            or not isinstance(nested, dict)
                            or any(not isinstance(names, list) or not all(isinstance(n, str) for n in names)
                                   for names in (event.get("fields", []), *nested.values()))):
                        raise ValueError
                except (ValueError, KeyError, TypeError):
                    raise ValueError(f"Expected a wire-trace event at line {number} of {Path(path).name}.") from None
                yield number, event


def traffic(spec, paths):
    """Count messages containing known fields, once per field per envelope. Never copy values."""
    counts, nested = {}, {}
    actions = {n: name for name, n in spec["transport"]["actions"].items()}
    fields = {k: {f["name"] for f in v} for k, v in spec["messages"].items()}
    roots = {n: item["message"] for n, item in spec["commands"].items() if item["message"]}
    child_types = fields.keys() - set(roots.values())
    observed = set()
    total = opaque = unknown = checked = with_nested = 0

    def count_fields(name, names, result):
        for field in sorted(fields[name].intersection(names)):
            observed.add((name, field))
            result[field] = result.get(field, 0) + 1

    for number, event in _trace_events(paths):
        command, direction = event["command_id"], event["direction"]
        declared = spec["commands"].get(command, {})
        if (event.get("schema", spec["schema"]) != spec["schema"]
                or event.get("command") not in (None, declared.get("name"))):
            raise ValueError(f"Command {command} on line {number} does not match this schema.")
        total += 1
        row = counts.setdefault(command, {}).setdefault(
            direction, {"count": 0, "opaque": 0, "actions": {}, "fields": {}, "unknown_fields": 0})
        row["count"] += 1
        if not event["decoded"]:
            opaque += 1
            row["opaque"] += 1
            continue
        if "unknown_bytes" in event:
            checked += 1
            if event["unknown_bytes"]:
                unknown += 1
                row["unknown_fields"] += 1
        if command not in roots:
            continue
        root = roots[command]
        count_fields(root, event.get("fields", []), row["fields"])
        if "action" in fields[root]:
            action = actions.get(event["action"], "unknown") if "action" in event else "default or absent"
            row["actions"][action] = row["actions"].get(action, 0) + 1
        if "nested_fields" in event:
            with_nested += 1
            for name, names in event["nested_fields"].items():
                if name in child_types:
                    child = nested.setdefault(name, {}).setdefault(direction, {"fields": {}})
                    count_fields(name, names, child["fields"])
    seen = roots.keys() & counts.keys()
    observed_roots = [(name, field) for name, field in observed if name not in child_types]
    return {"summary": {"events": total, "seen": len(seen), "unseen": len(roots) - len(seen), "opaque": opaque,
                        "commands_with_fields": len({name for name, _ in observed_roots}),
                        "observed_root_fields": len(observed_roots), "root_fields": sum(len(fields[x]) for x in roots.values()),
                        "observed_fields": len(observed), "checked_for_nested_fields": with_nested,
                        "checked_for_unknown_fields": checked, "with_unknown_fields": unknown},
            "other_ids": sorted(counts.keys() - roots.keys()), "commands": counts, "nested": nested}


def _nested_fields(message):
    """Record field names below the root without collecting scalar values, map keys or indices."""
    seen = {}

    def visit(msg):
        for field, value in msg.ListFields():
            if msg is not message:
                seen.setdefault(msg.DESCRIPTOR.full_name, set()).add(field.name)
            if field.message_type is None:
                continue
            if field.message_type.GetOptions().map_entry:
                if field.message_type.fields_by_name["value"].message_type is not None:
                    for item in value.values():
                        visit(item)
            elif field.is_repeated:
                for item in value:
                    visit(item)
            else:
                visit(value)

    visit(message)
    return {name: sorted(names) for name, names in seen.items()}


def recall_update(preset, request_id):
    """The editor's 4.1 working-preset update. Leave reason absent, including on the wire."""
    message = protocol.message_class("RecallPreset", "4.1")(action=protocol.ACTION["UPDATE"], request_id=request_id)
    message.preset.CopyFrom(preset)
    return message


def recall_reports(preset, request_id):
    """Frame the same update for offline comparison. No transport is opened."""
    message = recall_update(preset, request_id)
    return protocol.message_to_reports(protocol.encode_message("RecallPreset", message.SerializeToString()))


def recall_preview(preset):
    """Round-trip the complete message, including information the desk's Chain does not represent."""
    reports = recall_reports(preset, 1)
    rows = [(n, 0, "0x00", data.hex()) for n, data in enumerate(reports, 1)]
    event, = decode_rows(rows, "4.1")
    return {"command": event["command"], "action": event["action"], "reports": len(reports),
            "preset_bytes": event["preset_bytes"], "reason_present": "reason" in event["fields"],
            "sent": False}


def capture_fields(tshark, path, device):
    """Read a saved capture with TShark. Filter to one USB address before extracting report data."""
    usb_filter = (f"usb.device_address == {device} && usb.data_len > 0 "
                  "&& (usb.endpoint_address == 0x00 || usb.endpoint_address == 0x81)")
    command = [str(tshark), "-n", "-r", str(path), "-Y",
               usb_filter, "-T", "fields", "-E", "occurrence=f"]
    for field in FIELDS:
        command.extend(("-e", field))
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "TShark could not read the USB capture.")
    return csv.reader(StringIO(result.stdout), delimiter="\t")


def report_from(columns):
    """Find a full QC HID report among the payload fields for one URB."""
    for column in columns:
        try:
            packet = bytes.fromhex(column.replace(":", ""))
        except ValueError:
            continue
        if (len(packet) == protocol.REPORT_SIZE + 1
                and packet[0] in (protocol.REPORT_HOST_TO_QC, protocol.REPORT_QC_TO_HOST)
                and 0 < packet[1] <= protocol.CHUNK_MAX
                and packet[2] in (protocol.FLAG_FIRST, protocol.FLAG_MIDDLE, protocol.FLAG_LAST,
                                  protocol.FLAG_SINGLE)):
            return packet
    return None


def decode_rows(rows, version, *, values=False):
    """Reassemble each direction separately and label decoded commands with frame/time provenance."""
    buffers = {protocol.REPORT_HOST_TO_QC: protocol.Reassembler(),
               protocol.REPORT_QC_TO_HOST: protocol.Reassembler()}
    started = {}
    commands = protocol.commands(version)
    for frame, at, endpoint, *payload in rows:
        report = report_from(payload)
        if report is None:
            continue
        report_id, flags = report[0], report[2]
        if flags & protocol.FLAG_FIRST:
            started[report_id] = (int(frame), float(at))
        if report_id not in started:
            continue
        for envelope in buffers[report_id].feed(report, has_report_id=True):
            first_frame, begin = started.pop(report_id)
            command, body, _ = protocol.decode_message(envelope)
            if command is None:
                continue
            direction = "host-to-qc" if report_id == protocol.REPORT_HOST_TO_QC else "qc-to-host"
            event = {"frame": first_frame, "last_frame": int(frame), "at": begin, "endpoint": endpoint,
                     "direction": direction, "command_id": command,
                     "command": commands.get(command), "payload_bytes": len(body), "schema": version}
            try:
                message = protocol.message_class(commands[command], version).FromString(body)
            except (KeyError, DecodeError):
                event["decoded"] = False
            else:
                event["decoded"] = True
                event["nested_fields"] = _nested_fields(message)
                event["fields"] = [field.name for field, _ in message.ListFields()]
                if "action" in event["fields"]:
                    event["action"] = message.action
                if "request_id" in event["fields"]:
                    event["request_id"] = message.request_id
                for field in ("preset", "preset_payload"):
                    if field in event["fields"] and event["command"] in ("RecallPreset", "File", "Grid"):
                        payload = getattr(message, field)
                        event["preset_bytes"] = payload.ByteSize()
                        event["chain_count"] = len(payload.chains)
                        if event["command"] == "RecallPreset" and message.HasField("reason"):
                            event["reason"] = message.reason
                before = message.ByteSize()
                message.DiscardUnknownFields()
                event["unknown_bytes"] = before - message.ByteSize()
                if values:
                    event["values"] = MessageToDict(message, preserving_proto_field_name=True)
            yield event
