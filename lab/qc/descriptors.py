"""Read Cortex Control's two QC protobuf descriptors without running the application."""

import csv
from hashlib import sha256
from pathlib import Path
import re

from google.protobuf.descriptor_pb2 import FileDescriptorProto, FileDescriptorSet, FieldDescriptorProto
from google.protobuf.descriptor_pool import DescriptorPool
from google.protobuf.message import DecodeError
from qc_mcp import protocol


CONTROL_4_1_0 = "9be548fb6cbd2e8c80715015c2a2f0f248c9b01a7165004e2b017ffe2b14e65a"
FILES = ("Preset.proto", "ProductionAutomation.proto")
SYNTAX = b"\x62\x06proto3"  # FileDescriptorProto.syntax, the last field of the editor's proto3 descriptors


def _embedded(image, name):
    """Parse a complete descriptor. A filename or a reference in another file's imports is insufficient."""
    marker = b"\x0a" + bytes([len(name)]) + name.encode("ascii")
    matches = {}
    start = image.find(marker)
    while start != -1:
        end = image.find(SYNTAX, start)
        if end != -1:
            raw = image[start:end + len(SYNTAX)]
            try:
                item = FileDescriptorProto.FromString(raw)
            except DecodeError:
                pass
            else:
                if item.name == name and item.syntax == "proto3" and item.message_type:
                    matches[raw] = start
        start = image.find(marker, start + len(marker))
    if len(matches) != 1:
        raise ValueError(f"Expected one distinct {name} descriptor in Cortex Control. Found {len(matches)}.")
    return next(iter(matches.items()))


def extract(editor):
    """Return the exact embedded bytes and their offsets in the installed executable."""
    image = Path(editor).read_bytes()
    files, offsets = {}, {}
    for name in FILES:
        files[name], offsets[name] = _embedded(image, name)
    # MSVC embeds enclosing method names in lambda type names. Some methods leave no such record.
    senders = {}
    for method, family in re.findall(rb"\?\?(\w+)@(\w+)MessageSender@common@cortex@neural@@", image):
        senders.setdefault(family.decode("ascii"), set()).add(method.decode("ascii"))
    return files, {"kind": "Cortex Control", "sha256": sha256(image).hexdigest(), "offsets": offsets,
                   "sender_methods": {k: sorted(v) for k, v in sorted(senders.items())}}


def _bundled(version):
    data = Path(protocol.descriptor_path(version)).read_bytes()
    return {file.name: file.SerializeToString() for file in FileDescriptorSet.FromString(data).file}


def descriptor_set(files):
    """A standard FileDescriptorSet for other protobuf tools, in dependency order."""
    result = FileDescriptorSet()
    for name in FILES:
        result.file.add().ParseFromString(files[name])
    return result.SerializeToString()


def _type_index(files):
    pool = DescriptorPool()
    messages, enums, maps, declarations = {}, {}, set(), {}

    def visit_enum(enum):
        enums[enum.full_name] = {v.name: v.number for v in enum.values}

    def visit(msg, raw):
        key = msg.full_name
        declarations[key] = msg.file.name
        if raw.options.map_entry:
            maps.add(key)
        fields = messages[key] = []
        for field, definition in zip(msg.fields, raw.field, strict=True):
            entry = {"id": field.number, "name": field.name,
                     "type": FieldDescriptorProto.Type.Name(field.type).removeprefix("TYPE_").lower(),
                     "repeated": field.is_repeated, "presence": field.has_presence}
            if field.message_type is not None:
                entry["message"] = field.message_type.full_name
                if field.message_type.GetOptions().map_entry:
                    entry["map"] = True
            if field.enum_type is not None:
                entry["enum"] = field.enum_type.full_name
            if definition.proto3_optional:
                entry["optional"] = True
            elif field.containing_oneof is not None:
                entry["oneof"] = field.containing_oneof.name
            if field.is_packed:
                entry["packed"] = True
            fields.append(entry)
        for enum in msg.enum_types:
            visit_enum(enum)
        for child, definition in zip(msg.nested_types, raw.nested_type, strict=True):
            visit(child, definition)

    for name in FILES:
        try:
            file = pool.AddSerializedFile(files[name])
        except (TypeError, ValueError) as error:
            raise ValueError(f"Cannot resolve {name} and its dependencies.") from error
        for enum in file.enum_types_by_name.values():
            visit_enum(enum)
        for msg in FileDescriptorProto.FromString(files[name]).message_type:
            visit(file.message_types_by_name[msg.name], msg)
    return messages, enums, maps, declarations


def _sender_map(commands, messages):
    """Resolve the reviewed Windows 4.1.0 field paths to protobuf tag numbers."""
    command_ids = {c["name"]: n for n, c in commands.items()}
    fields = {key: {field["name"]: field for field in group} for key, group in messages.items()}
    result = {}
    with Path(__file__).with_name("senders_4_1_0.tsv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file, delimiter="\t"):
            number = command_ids[row["family"]]
            key = row["family"] + "." + row["method"]
            paths = {}
            for path in row["paths"].split():
                current = commands[number]["message"]
                tags = paths[path] = []
                for part in path.split("."):
                    field = fields[current][part]
                    tags.append(field["id"])
                    current = field.get("message")
            result[key] = {"command_id": number, "actions": row["actions"].split(), "fields": paths,
                           "note": row["note"], "sender_rva": "0x" + row["sender_rva"],
                           "writer_rva": "0x" + row["writer_rva"]}
    return result


def inventory(version, editor=None):
    """Use the command enum from the selected files. The pinned SDK is a separate comparison."""
    sdk = _bundled(version)
    files, source = extract(editor) if editor is not None else (sdk, {"kind": "qc-mcp"})
    source["compared_with"] = version
    source["files"] = {name: {"bytes": len(data), "sha256": sha256(data).hexdigest(),
                              "matches_sdk": data == sdk.get(name)} for name, data in files.items()}
    messages, enums, maps, declarations = _type_index(files)
    prefix = protocol.PACKAGE + "."
    try:
        ids = enums[prefix + "CortexMessageType.Enum"]
        actions = enums[prefix + "MessageAction.Enum"]
    except KeyError as error:
        raise ValueError("The editor's QC command or action enum is missing.") from error
    commands = {}
    for name, number in ids.items():
        if name == "NumberOfMessageTypes":
            continue
        root = prefix + name + "Message"
        if number in commands:
            raise ValueError(f"Ambiguous command ID {number}.")
        commands[number] = {"name": name, "message": root if root in messages else None}
    source["command_ids_match_sdk"] = {n: c["name"] for n, c in commands.items()} == protocol.commands(version)
    source["actions_match_sdk"] = actions == protocol.ACTION
    summary = {"command_messages": sum(bool(c["message"]) for c in commands.values()),
               "messages": len(messages), "messages_with_fields": sum(bool(fields) for fields in messages.values()),
               "fields": sum(map(len, messages.values())), "enums": len(enums), "enum_values": sum(map(len, enums.values())),
               "maps": len(maps)}
    if editor is not None:
        methods = source["sender_methods"]
        summary["sender_methods"] = sum(map(len, methods.values()))
        summary["commands_with_methods"] = sum(c["name"] in methods for c in commands.values() if c["message"])
    spec = {"schema": version if files == sdk else "editor", "source": source, "summary": summary,
            "commands": commands, "messages": messages, "enums": enums, "map_entries": sorted(maps),
            "declared_in": declarations}
    # Two builds can share the same schema and sender names but populate different fields.
    if source.get("sha256") == CONTROL_4_1_0:
        source["editor_build"] = "4.1.0"
        spec["senders"] = _sender_map(commands, messages)
        summary["mapped_senders"] = len(spec["senders"])
    return spec, files
