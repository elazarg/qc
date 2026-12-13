"""Which slots on the unit are the app's, and the cache of chains already built.

One table says which slots the app may write. Everything that writes asks it.

- The build slot (My Presets 255, "Tone Lab Preview") is where a chain is
  assembled. Nothing is kept there.
- The cache is the last 32 slots of the Tone Lab setlist, below the slot the
  old app uses (Tone Lab 255). A chain built once is stored there under a name
  made from its digest, and recalled after that: a recall takes 1 to 3 s, a
  build 11 to 17 s. A cache slot is reused oldest first.
- A saved preset goes to the lowest free slot of the Tone Lab setlist below
  the cache.

A slot is the app's to write only if the directory shows it empty or holding
a name the app gave it. The old app's working slots (My Presets 254, Tone Lab
255) are left to it while both exist.

The player's preset is borrowed with `borrowed`: what was selected is noted
on disk before anything else is loaded, and selected again afterwards, also
after a crash, by `recover` when the app next starts.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path

from lab.qc.unit import Moved, same_slot
from lab.sound.grid import fingerprint
from lab.sound.sounds import write_whole

MY_PRESETS = "/media/p4/Presets/My Presets"
TONE_LAB_NAME = "Tone Lab"
BUILD = {"folder_key": MY_PRESETS, "position": 255, "is_factory": False}
BUILD_NAME = "Tone Lab Preview"
OLD_APP = ({"folder_key": MY_PRESETS, "position": 254}, {"folder_key": "/media/p4/Presets/Tone Lab", "position": 255})
CACHE_SLOTS = range(222, 254)
CACHE_PREFIX = "TL "


UNSAVED = ("The preset on the Quad Cortex has unsaved changes (or the unit did not say). Save or discard them on "
           "the unit; Tone Lab leaves it alone until then.")


class Unsaved(RuntimeError):
    """The preset on the unit has unsaved edits, or the unit did not say. Nothing was recalled over it."""


class NotOurs(RuntimeError):
    """The slot holds something the app did not put there. It was left untouched."""


def cache_name(digest):
    return f"{CACHE_PREFIX}{digest[:12]}"


def saving_layout(listing):
    """Read a complete destination table. A missing, unnamed or read-only file cannot be replaced."""
    found = [row for row in listing.get("presets", [])
             if row.get("name", "").casefold() == TONE_LAB_NAME.casefold() and not row.get("is_factory")]
    if len(found) != 1:
        raise RuntimeError("The Quad Cortex did not list one Tone Lab setlist.")
    folder = found[0]
    files = folder.get("files", [])
    if (len(files) != 256 or [row.get("index") for row in files] != list(range(256))
            or folder.get("is_readonly") or folder.get("is_downloads") or folder.get("is_plugin")):
        raise RuntimeError("The Quad Cortex listed the writable Tone Lab setlist incompletely.")
    return folder["key"], {i: (files[i].get("name") or "", bool(files[i].get("is_readonly")
                                                                or (files[i].get("key") and not files[i].get("name"))))
                           for i in range(min(CACHE_SLOTS))}


class Slots:
    """The app's slots on one unit, and the record of what is cached in them."""

    def __init__(self, unit, folder):
        self.unit = unit
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.cache_keys = frozenset()
        self.index_file = self.folder / "cache.json"
        self.marker = self.folder / "borrowed.json"
        self.directory = None
        self.listing = None
        self.tone_lab = None

    # ---- the directory ----

    def refresh(self, listing=None):
        """Read the unit's directory, and find the Tone Lab setlist."""
        if listing is None:
            listing = self.unit.device.list_directory()
        self.listing = listing
        self.directory = {row["key"]: row for row in listing.get("presets", [])}
        found = [row for row in self.directory.values()
                 if row.get("name", "").casefold() == TONE_LAB_NAME.casefold() and not row.get("is_factory")]
        if len(found) != 1:
            self.tone_lab = None
            raise RuntimeError(f'Create a setlist named "{TONE_LAB_NAME}" on the Quad Cortex. The app keeps its '
                               "sounds there.")
        self.tone_lab = found[0]["key"]
        files = {row["index"]: row.get("name") for row in found[0].get("files", [])}
        self.cache_keys = frozenset(key for key, entry in self.index().items()
                                    if files.get(entry["position"]) == cache_name(key) and entry.get("grid")
                                    and entry.get("firmware") == self.unit.firmware)
        return self.directory

    def saving_slots(self):
        return saving_layout(self.listing)[1]

    def held(self, slot):
        """The name the directory shows in a slot, or "" for an empty one."""
        if self.directory is None:
            self.refresh()
        folder = self.directory.get(slot["folder_key"])
        if folder is None:
            raise RuntimeError("The Quad Cortex did not list that setlist.")
        files = {row["index"]: row for row in folder.get("files", [])}
        # The unit lists every slot of a setlist, empty ones too. A slot missing from the listing is not known to
        # be empty, so nothing is written there.
        if slot["position"] not in files:
            raise RuntimeError("The Quad Cortex listed the setlist incompletely. Nothing was written; try again.")
        return files[slot["position"]].get("name", "") or ""

    def claim(self, slot, name):
        """Refuse unless the slot is empty or already holds a preset the app named `name`."""
        if any(same_slot(slot, other) for other in OLD_APP):
            raise NotOurs("That slot belongs to the old Tone Lab.")
        held = self.held(slot)
        mine = (same_slot(slot, BUILD) and held == name == BUILD_NAME) or (
            name.startswith(CACHE_PREFIX) and self.cache_owner(slot, held))
        if held and not mine:
            raise NotOurs(f"The slot holds {held!r}. Tone Lab left it untouched.")

    def cache_owner(self, slot, held):
        """Both the saved name and the index must identify this as a working copy."""
        return (slot and slot["folder_key"] == self.tone_lab and slot["position"] in CACHE_SLOTS
                and any(entry["position"] == slot["position"] and held == cache_name(key)
                        for key, entry in self.index().items()))

    def tone_lab_slot(self, position):
        if self.tone_lab is None:
            self.refresh()
        return {"folder_key": self.tone_lab, "position": position, "is_factory": False}

    def free_for_saving(self):
        """The lowest empty slot of the Tone Lab setlist below the cache."""
        self.refresh()
        selected = self.unit.position()
        for position, (name, locked) in self.saving_slots().items():
            slot = self.tone_lab_slot(position)
            if not name and not locked and not same_slot(slot, selected):
                return slot
        raise RuntimeError('The "Tone Lab" setlist is full.')

    def claim_save(self, slot):
        if slot.get("folder_key") != self.tone_lab or slot.get("position") not in range(min(CACHE_SLOTS)):
            raise NotOurs("The Tone Lab setlist changed. Check the set and try again.")
        name, locked = self.saving_slots()[slot["position"]]
        if name or locked or same_slot(slot, self.unit.position()):
            raise NotOurs(f"Tone Lab {slot['position'] + 1} is occupied, locked or selected. It was left alone.")

    # ---- the cache ----

    def index(self):
        try:
            index = json.loads(self.index_file.read_text(encoding="utf-8"))
            if not isinstance(index, dict) or not all(
                    isinstance(entry, dict) and entry.get("position") in CACHE_SLOTS
                    and isinstance(entry.get("used"), str) for entry in index.values()):
                raise ValueError("Invalid cache index")
            return index
        except FileNotFoundError:
            return {}
        except (OSError, ValueError) as error:
            raise RuntimeError("Could not read cache.json. The original file has been left alone.") from error

    def _write_index(self, index):
        write_whole(self.index_file, json.dumps(index, indent=1))
        self.cache_keys = self.cache_keys.intersection(index)

    def cached(self, digest):
        """The slot holding a chain with this digest, or None."""
        entry = self.index().get(digest)
        return self.tone_lab_slot(entry["position"]) if entry and digest in self.cache_keys else None

    def place_for(self, digest):
        """A cache slot for a new chain: an empty one, or the one used longest ago."""
        index = self.index()
        # An older index without a verified grid still identifies the app's own slot.
        if digest in index:
            previous = self.tone_lab_slot(index[digest]["position"])
            if self.held(previous) == cache_name(digest):
                return previous
        taken = {entry["position"]: key for key, entry in index.items()}
        for position in CACHE_SLOTS:
            held = self.held(self.tone_lab_slot(position))
            if not held:
                return self.tone_lab_slot(position)
        available = [key for pos, key in taken.items() if pos in CACHE_SLOTS
                     and self.held(self.tone_lab_slot(pos)) == cache_name(key)]
        oldest = min(available, key=lambda key: index[key]["used"], default=None)
        if oldest is None:
            raise RuntimeError("No cache slot is free: the Tone Lab setlist's last slots hold other presets.")
        return self.tone_lab_slot(index[oldest]["position"])

    def verified_grid(self, digest):
        """A matching TL name alone cannot detect changes outside the editable chain."""
        entry = self.index().get(digest, {})
        return (self.unit.recalled_preset is not None and entry.get("firmware") == self.unit.firmware
                and entry.get("grid") == fingerprint(self.unit.recalled_preset))

    def remember(self, digest, slot):
        index = {key: entry for key, entry in self.index().items() if entry["position"] != slot["position"]}
        index[digest] = {"position": slot["position"], "used": datetime.now(timezone.utc).isoformat(),
                         "firmware": self.unit.firmware, "grid": fingerprint(self.unit.recalled_preset)}
        self._write_index(index)
        self.cache_keys = self.cache_keys.union((digest,))

    def touch(self, digest):
        index = self.index()
        if digest in index:
            index[digest]["used"] = datetime.now(timezone.utc).isoformat()
            self._write_index(index)

    def forget(self, digest):
        index = self.index()
        if index.pop(digest, None) is not None:
            self._write_index(index)

    # ---- borrowing the player's preset ----

    def note_borrowed(self):
        position, scene = self.unit.position(), self.unit.scene()
        record = {"position": position, "scene": scene, "name": self.unit.name()}
        write_whole(self.marker, json.dumps(record))
        return record

    def may_leave(self, *, directory_checked=False):
        """Refuse to move away from a preset with unsaved edits, or whose state the unit did not tell: recalling
        another preset would discard them. Only the app's working slots are left whatever their state (their
        edits are the app's own); a saved preset, the player's or one in the Tone Lab setlist, is checked."""
        if self.scratch(self.unit.position(), fresh=not directory_checked):
            return
        if self.unit.dirty() is not False:
            raise Unsaved(UNSAVED)

    def ours(self, slot):
        """Whether a slot is one the app works in: the build slot, or any slot of the Tone Lab setlist,
        which is the app's (the player said so on 2026-11-19), saved sounds included."""
        if same_slot(slot, BUILD):
            return True
        return bool(self.tone_lab and slot and slot.get("folder_key") == self.tone_lab)

    def scratch(self, slot, fresh=False):
        """The build slot or a cache slot: the app's working slots, never a preset anybody saved. The build slot
        counts only while the directory shows it empty or the app's (with `fresh`, read again first): the player
        may have saved a preset of their own there."""
        if same_slot(slot, BUILD):
            try:
                if fresh:
                    self.refresh()
                return self.held(BUILD) in ("", BUILD_NAME)
            except RuntimeError:
                return False
        if slot and slot.get("folder_key") == self.tone_lab and slot.get("position") in CACHE_SLOTS:
            return self.cache_owner(slot, self.unit.name() if fresh else self.held(slot))
        return False

    def give_back(self, record, also=None):
        """Select the player's preset and scene again, if the unit is still where the app left it: a working
        slot, the exact slot the app last put up (unless the player has edited it since), or `also`, a preset of
        the player's the app itself moved to (to read it). A preset the player chose on the unit meanwhile is left
        alone, saved Tone Lab presets included."""
        position = self.unit.position()
        placed = same_slot(position, self.unit.slot) or (also is not None and same_slot(position, also))
        # A preset the app put up or read is left only when it has no edits: the player may have edited it.
        if self.scratch(position, fresh=True) or (placed and self.unit.dirty() is False):
            self.unit.slot = None
            self.unit.recall(record["position"])
            if self.unit.scene() != record["scene"]:
                self.unit.select_scene(record["scene"])
        self.marker.unlink(missing_ok=True)

    def recover(self):
        """After a crash: give back the preset that was borrowed, if a record of it was left."""
        try:
            record = json.loads(self.marker.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as error:
            raise RuntimeError("Could not read borrowed.json. The original file has been left alone.") from error
        if self.tone_lab is None:
            try:
                self.refresh()
            except RuntimeError:
                pass
        self.give_back(record, also=record.get("visited"))
        return record

    def note_visit(self, slot):
        """Remember a saved slot the app may select so a restart can return the borrowed preset."""
        try:
            record = json.loads(self.marker.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        record["visited"] = slot
        write_whole(self.marker, json.dumps(record))

    @contextmanager
    def borrowed(self):
        """Work on the app's slots, and leave the player's preset selected afterwards."""
        self.may_leave()
        record = self.note_borrowed()
        try:
            yield record
        finally:
            try:
                self.give_back(record)
            except Moved:
                self.marker.unlink(missing_ok=True)
