"""Placement and recovery for the numbered copies made by Save the set to QC."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from lab.qc import versions
from lab.qc.library import place
from lab.qc.slots import CACHE_SLOTS, NotOurs
from lab.qc.unit import Moved, Stopped, same_slot
from lab.sound.sounds import write_whole


class NeedsVerification(RuntimeError):
    """A saved preset would need to be recalled before the set can use it."""


def content(preset, firmware):
    """Hash the complete playable read, including fields the desk cannot edit."""
    playable = deepcopy(preset)
    for field in ("name", "hash", "date", "author_name", "author_id", "tags", "created_version",
                  "modified_version", "oldest_compatible_version", "cloud_id", "description"):
        if field in playable.DESCRIPTOR.fields_by_name:
            playable.ClearField(field)
    return {"firmware": firmware, "digest": sha256(playable.SerializeToString(deterministic=True)).hexdigest()}


def path(folder):
    return Path(folder) / "set-save.json"


def pending(folder):
    file = path(folder)
    try:
        record = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise OSError("Set save record could not be read. It was left alone.") from error
    if not (isinstance(record, dict) and isinstance(record.get("operation"), str) and isinstance(record.get("slot"), dict)
            and isinstance(record["slot"].get("folder_key"), str) and type(record["slot"].get("position")) is int
            and record["slot"]["position"] in range(min(CACHE_SLOTS)) and isinstance(record.get("name"), str)
            and isinstance(record.get("expected", {}), dict)):
        raise OSError("Set save record is incomplete. It was left alone.")
    return record


def reserve(folder, operation):
    if pending(folder) is not None:
        raise OSError("An earlier set save still needs checking.")
    write_whole(path(folder), json.dumps(operation))


def expect(folder, operation, preset, firmware):
    if pending(folder) != operation:
        raise OSError("The set save changed before the preset was written.")
    expected = content(preset, firmware)
    write_whole(path(folder), json.dumps({**operation, "expected": expected}))
    return expected


def finish(folder, operation):
    record = pending(folder)
    if record is None or record["operation"] != operation["operation"]:
        raise OSError("The set save record changed.")
    path(folder).unlink()


def or_empty(folder, records, rows, *, contiguous=False):
    """For each chosen row, keep an ordered prefix and place the rest into known free switches."""
    free = [position for position, (name, locked) in sorted(records.items()) if not name and not locked]
    kept = []
    conflict = None
    for row in rows:
        receipt = row.get("receipt")
        slot = receipt.get("slot", {}) if receipt else {}
        position = slot.get("position")
        if slot.get("folder_key") != folder or position not in records:
            break
        name, _ = records[position]
        if not name or (kept and position <= kept[-1]):
            break
        if contiguous and (not receipt.get("content") or (kept and position != kept[-1] + 1)):
            break
        if name != row["name"]:
            conflict = (row["number"], f"{place(position)} holds {name!r}.")
            break
        kept.append(position)

    for count in range(len(kept), -1, -1):
        prefix = kept[:count]
        needed = len(rows) - count
        after = [position for position in free if not prefix or position > prefix[-1]]
        if not needed:
            tail = []
        elif not contiguous:
            tail = after[:needed]
        else:
            empty = set(after)
            starts = after if not prefix else [prefix[-1] + 1]
            tail = next((list(range(start, start + needed)) for start in starts
                         if all(position in empty for position in range(start, start + needed))), [])
        if len(tail) == needed:
            placements = [{**row, "slot": {"folder_key": folder, "position": position, "is_factory": False},
                           "keep": i < count} for i, (row, position) in enumerate(zip(rows, prefix + tail))]
            return placements, conflict
    number = rows[len(kept)]["number"]
    need = len(rows) - len(kept)
    words = "consecutive free slots" if contiguous else "free slots in order"
    return [], conflict or (number, f"The remaining {need} songs need {words} in Tone Lab.")


def selection(engine):
    unit = engine.unit
    position = unit.position()
    if not position:
        raise Moved("The Quad Cortex did not say which preset is selected.")
    return {"position": position, "scene": unit.scene(), "managed": same_slot(position, unit.slot)}


def check_selection(unit, expected):
    if not same_slot(unit.position(), expected):
        raise Moved("The selected preset changed. Check the set again.")


def restore(engine, start, last):
    """Leave the selection where it began if it is still on the slot this check put up."""
    unit, slots = engine.unit, engine.slots
    if last is None or not same_slot(unit.position(), last):
        return
    if not same_slot(start["position"], last):
        slots.may_leave(directory_checked=True)
        check_selection(unit, last)
        unit.slot = None
        unit.recall(start["position"])
    unit.slot = start["position"]
    try:
        if unit.scene() != start["scene"]:
            unit.select_scene(start["scene"])
    finally:
        if not start["managed"]:
            unit.slot = None
        slots.note_visit(None)


def checked_plan(engine, rows, group, contiguous, journal_folder, verify_recall, *, stop=None):
    """Reconcile one interrupted write, then verify only the saved songs kept by this plan."""
    unit, slots = engine.unit, engine.slots
    slots.refresh()
    directory = slots.saving_slots()
    start = selection(engine)
    rows = [dict(row) for row in rows]
    available = dict(directory)
    selected = start["position"]
    if selected["folder_key"] == slots.tone_lab and selected["position"] in available:
        position = selected["position"]
        available[position] = available[position][0], True
    last = None

    def verify(row, proof):
        nonlocal last
        slot = row["slot"]
        where = place(slot["position"])
        if not proof or proof.get("firmware") != unit.firmware:
            raise NotOurs(f"{row['name']} at {where} has no verified contents for this firmware.")
        if stop is not None and stop.is_set():
            raise Stopped("Set check stopped.")
        previous = last or start["position"]
        check_selection(unit, previous)
        if not same_slot(previous, slot):
            if not verify_recall:
                raise NeedsVerification()
            slots.may_leave(directory_checked=True)
            check_selection(unit, previous)
            engine.shown = None
            slots.note_visit(slot)
            unit.slot = None
            try:
                unit.recall(slot)
            finally:
                if same_slot(unit.position(), slot):
                    last = slot
        if unit.dirty() is not False:
            raise NotOurs(f"{row['name']} at {where} has unsaved edits. Save or discard them on QC.")
        preset = unit.device.get_current_preset()
        check_selection(unit, slot)
        if (preset is None or preset.name != row["name"] or content(preset, unit.firmware) != proof
                or unit.dirty() is not False):
            raise NotOurs(f"{row['name']} at {where} changed. It was left alone.")
        return preset

    recovered = None
    verified = []
    operation = pending(journal_folder)
    try:
        if operation:
            slot = operation["slot"]
            name, locked = directory[slot["position"]]
            if slot["folder_key"] != slots.tone_lab or locked or (name and name != operation["name"]):
                raise NotOurs(f"The interrupted save for {operation['name']} at {place(slot['position'])} changed. "
                              "Check that slot on QC.")
            if name:
                unit.recalled_preset = verify(operation, operation.get("expected"))
                versions.remember(slots.folder, unit, slot, "save")
                recovered = {**operation, "content": operation["expected"]}
                for row in rows:
                    if group == operation.get("group") and all(row.get(key) == operation.get(key)
                                                               for key in ("number", "name", "sound", "knobs", "chain")):
                        row["receipt"] = recovered
        usable = [{**row, "receipt": row.get("receipt") if (row.get("receipt") or {}).get("input", engine.physical_input)
                   == engine.physical_input else None} for row in rows]
        placements, conflict = or_empty(slots.tone_lab, available, usable, contiguous=contiguous)
        error = conflict
        if error is None:
            for row in placements:
                if not row["keep"]:
                    continue
                try:
                    if not (recovered and same_slot(recovered["slot"], row["slot"])):
                        verify(row, row["receipt"].get("content"))
                    verified.append(row["slot"]["position"])
                except NotOurs as problem:
                    error = row["number"], str(problem)
                    break
    except NeedsVerification:
        return {"folder": slots.tone_lab, "directory": directory, "review": True}
    finally:
        restore(engine, start, last)
    return {"folder": slots.tone_lab, "directory": directory, "rows": placements, "conflict": error,
            "start": start, "operation": operation, "recovered": recovered, "recalled": last is not None,
            "input": engine.physical_input, "verified": verified}


def return_to_player(engine, start, last, attempted, *, stop=None):
    """A failed build may still be on its own scratch slot or on the attempted destination."""
    current = engine.unit.position()
    if attempted is None:
        return start["managed"] and same_slot(current, start["position"])
    if same_slot(current, last) or same_slot(current, attempted) or engine.slots.scratch(current, fresh=True):
        restore(engine, start, current)
    return start["managed"] and same_slot(engine.unit.position(), start["position"])
