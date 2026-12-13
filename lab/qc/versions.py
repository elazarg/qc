"""Private source copies for Versions, never submitted as whole presets to the QC.

Keep the exact export bytes (or a serialization of the confirmed device read) beside a
searchable description. The source and its address identify a version. A new name or new
contents at the same address leave the previous version available.
"""

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re

from google.protobuf.message import DecodeError
from qc_mcp import leveling, protocol

from lab.qc import assets, native
from lab.sound import catalog
from lab.sound.chain import SCENES, from_preset, in_scene, same
from lab.sound.grid import GRID
from lab.sound.sounds import Sound, write_whole


def _key(data, schema, firmware, slot):
    header = json.dumps([schema, firmware, slot], sort_keys=True).encode()
    return sha256(header + b"\0" + data).hexdigest()


def _omitted(preset):
    """Performance data the editable sound won't import. Keep unknowns in the private source."""
    omitted = []
    fields = {field.name for field, _ in preset.ListFields()} - set(GRID)
    if native.sends_midi(preset):
        omitted.append("MIDI")
    if fields & {"tempo", "scene_tempo", "tempoProgramData"}:
        omitted.append("tempo")
    if fields & {"stomp_labels", "single_stomp_labels", "scene_colors", "legacy_stomp_mode_stomp_data"}:
        omitted.append("switch labels or colours")
    if fields & {"default_scene", "pan", "volume"}:
        omitted.append("preset defaults")
    known = deepcopy(preset)
    known.DiscardUnknownFields()
    if known != preset:
        omitted.append("unknown fields")
    return omitted


def keep(folder, preset, *, kind, slot=None, firmware=None, schema=None, raw=None):
    """Create an immutable local version. Re-reading the same copy is inexpensive."""
    from lab.qc.discovery import dependencies

    schema = schema or protocol.generation(firmware)
    data = raw if raw is not None else preset.SerializeToString(deterministic=True)
    key = _key(data, schema, firmware, slot)
    root = Path(folder) / "preset-versions"
    root.mkdir(parents=True, exist_ok=True)
    source = root / (key + ".pb")
    index = source.with_suffix(".json")
    if source.exists():
        if source.read_bytes() != data:
            raise ValueError("The local preset copy is damaged. It was left alone.")
    else:
        write_whole(source, data)
    if index.exists():
        previous = _record(index)
        if (previous["key"] != key or previous["slot"] != slot or previous["firmware"] != firmware
                or previous["schema"] != schema):
            raise ValueError("The version record changed. It was left alone.")
        return key
    chain = from_preset(preset)
    record = {"key": key, "at": datetime.now(timezone.utc).isoformat(), "slot": slot, "kind": kind,
              "name": preset.name or "Untitled", "schema": schema, "firmware": firmware,
              "chain": chain.to_record(), "dependencies": dependencies(chain), "omitted": _omitted(preset)}
    write_whole(index, json.dumps(record, ensure_ascii=False, allow_nan=False))
    return key


def remember(folder, unit, slot, kind):
    """A local storage fault must never turn a confirmed QC write into a retry."""
    try:
        return keep(folder, unit.recalled_preset, kind=kind, slot=slot, firmware=unit.firmware)
    except (OSError, ValueError, TypeError, KeyError) as error:
        try:
            with (Path(folder) / "errors.log").open("a", encoding="utf-8") as log:
                log.write(f"{datetime.now(timezone.utc).isoformat()} Local preset version unavailable. {error}\n")
        except OSError:
            pass
        return None


def _record(path):
    record = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(record, dict) or record.get("key") != path.stem
            or not re.fullmatch("[a-f0-9]{64}", path.stem)
            or record.get("schema") not in protocol.PROTOCOL_VERSIONS
            or not isinstance(record.get("name"), str) or not isinstance(record.get("at"), str)
            or not isinstance(record.get("chain"), dict) or not isinstance(record.get("omitted"), list)
            or not isinstance(record.get("dependencies"), list)
            or not all(isinstance(item, str) for item in record["omitted"])
            or not all(isinstance(item, dict) and {"row", "column", "key", "kind"} <= item.keys()
                       for item in record["dependencies"])
            or not isinstance(record.get("kind"), str) or not {"slot", "firmware"} <= record.keys()):
        raise ValueError("The local version record is incomplete.")
    datetime.fromisoformat(record["at"])
    return record


def listed(folder):
    """Summaries newest first. One broken entry should leave every other version accessible."""
    result = []
    for path in (Path(folder) / "preset-versions").glob("*.json"):
        try:
            result.append(_record(path))
        except (OSError, ValueError):
            continue
    return sorted(result, key=lambda row: row["at"], reverse=True)


def sound(folder, key):
    """Re-decode and verify the actual bytes before making a new History sound."""
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Choose a local preset version.")
    path = Path(folder) / "preset-versions" / (key + ".pb")
    record = _record(path.with_suffix(".json"))
    data = path.read_bytes()
    if _key(data, record["schema"], record["firmware"], record["slot"]) != key:
        raise ValueError("The saved source changed. Choose another version.")
    preset = protocol.message_class("RecallPreset", record["schema"])().preset
    try:
        preset.ParseFromString(data)
    except DecodeError as error:
        raise ValueError("The saved source could not be read.") from error
    chain = from_preset(preset)
    if not preset.chains or not chain.blocks:
        raise ValueError("This version has no blocks to audition.")
    if any(not block.info or block.info.plugin for _, _, block in chain.blocks):
        raise ValueError("This version needs an unsupported block. Open it in Cortex Control.")
    required = [item for _, _, block in chain.blocks for item in assets.references(block)]
    if required:
        library = {item.key.casefold(): item for item in assets.cached(folder) or ()}
        for item in required:
            found = library.get(item.key.casefold())
            if (found is None or found.kind != item.kind or
                    (found.capture_version and found.capture_version != item.capture_version)):
                raise ValueError(f"Check {item.name or item.key} on the QC and refresh the library.")
    ready = record["schema"] == "4.1" and native.keep(Path(folder), preset)
    if chain.native_only and not ready:
        raise ValueError("This version needs controls that only Cortex Control can restore.")
    return Sound(preset.name or "Untitled", chain, {"kind": "imported", "version": key}, tags=["snapshot"])


def changes(older, newer):
    """Describe known changes from an archived grid to a desk chain, in playing terms.

    A sparse design leaves defaults to the QC. Omit comparisons with those unknown values.
    Collapse a change shared by all scenes, but name the part for a scene-specific change.
    """
    lines = []
    partial = False

    def values(title, before, after, display=str):
        if before == after:
            return
        groups = {}
        for i in range(SCENES):
            a, b = in_scene(before, i), in_scene(after, i)
            if not same(a, b):
                groups.setdefault((display(a), display(b)), []).append(newer.labels[i] or "ABCDEFGH"[i])
        for (left, right), parts in groups.items():
            part = "" if len(parts) == SCENES else ", ".join(parts) + " · "
            lines.append(f"{part}{title} · {left} → {right}")
        if isinstance(before, tuple) != isinstance(after, tuple):
            lines.append(f"{title} · " + ("per scene" if isinstance(after, tuple) else "shared"))

    for i, (a, b) in enumerate(zip(older.labels, newer.labels)):
        if a != b:
            lines.append(f"Scene {'ABCDEFGH'[i]} · {a or 'unnamed'} → {b or 'unnamed'}")
    for r, (left, right) in enumerate(zip(older.rows, newer.rows), 1):
        if left.route != right.route:
            lines.append(f"Row {r} · routing changed")
        if left.split != right.split:
            lines.append(f"Row {r} · split changed")
        for kind in ("output", "mixer", "splitter"):
            a, b = dict(getattr(left, kind)), dict(getattr(right, kind))
            partial |= a.keys() != b.keys()
            for index in sorted(a.keys() & b.keys()):
                if kind == "output" and index == catalog.LANE_VOLUME:
                    values(f"Row {r} level", a[index], b[index], lambda v: f"{leveling.db_of(v):+.1f} dB")
                elif kind == "output" and index == catalog.LANE_MUTE:
                    values(f"Row {r} mute", a[index], b[index], lambda v: "on" if v >= .5 else "off")
                else:
                    values(f"Row {r} {kind} {index}", a[index], b[index])
        for c, (a, b) in enumerate(zip(left.cells, right.cells), 1):
            if a == b:
                continue
            cell = f"{r}.{c}"
            if a is None or b is None or a.model != b.model:
                lines.append(f"{cell} · {a.name if a else 'empty'} → {b.name if b else 'empty'}")
                continue
            label = f"{cell} {b.name}"
            values(label, a.bypass, b.bypass, lambda v: "off" if v else "on")
            if a.stomp != b.stomp:
                lines.append(f"{label} · footswitch changed")
            if a.expression != b.expression:
                lines.append(f"{label} · expression changed")
            old, new = a.values, b.values
            partial |= old.keys() != new.keys()
            params = {p.index: p for p in b.info.params} if b.info else {}
            for index in sorted(old.keys() & new.keys()):
                param = params.get(index)

                def display(value):
                    if isinstance(value, str) or param is None:
                        return str(value)
                    return f"{catalog.to_display(b.model, index, value):.3g} {param.units or ''}".rstrip()

                values(f"{label} {param.name if param else index}", old[index], new[index], display)
    if partial:
        lines.append("Some controls are unspecified.")
    elif not lines and older.source_grid != newer.source_grid:
        lines.append("The source grids differ outside the displayed values.")
    return lines
