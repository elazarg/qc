"""Setlists: songs in the order they are played, each with the sound chosen for it, saved to the unit in that order
(docs/PLAYING_FIRST.md, "Setlists").

    sets = Setlists(studio)              # the studio holds one
    sets.current()                       # the set open: {"name", "items": [{"request", "round", "sound"}]}
    sets.add("Comfortably Numb")         # a song at the end; its ideas are asked for in the background
    sets.pick(index)                     # its sound on the tile: the one chosen, or the first idea
    sets.use(index)                      # the sound on show is the one for this song
    sets.move(index, to) / sets.remove(index) / sets.rename(name) / sets.new_set() / sets.open_set(name)
    sets.save_set()                      # every song's sound saved to the Tone Lab setlist, in order, numbered

A song's ideas are asked for quietly (`Requests.new_round`, `quiet`), one song at a time, as soon as it is added:
the player asked for it by adding it (the call is theirs), and the answers wait in the set without taking over
the tile. What a
song is at, `status`: "waiting" (its ideas are on their way, or queued), "ideas" (three designs to choose from),
"chosen" (a sound was chosen for it), "saved" (that sound is on the unit), "failed" (asking went wrong; picking it
asks again).

Everything is kept in `setlists.json` in the data folder, written whole; a file that cannot be read is set aside
and not written over.
"""

import json
import re

from lab.sound.sounds import write_whole

FILE = "setlists.json"
NAME_LENGTH = 24            # a preset's name on the unit
READIED = 24                # songs readied in the unit's cache at most, of its 32 slots


class Setlists:
    def __init__(self, studio):
        self.studio = studio
        self.path = studio.folder / FILE
        self.queue = []             # requests whose ideas wait to be asked for, in order
        self.asking = None          # the request whose ideas are being asked for
        self.chosen = None          # the index of the song picked in the set open
        self.saving = None          # the songs still to save, while the set is being saved
        self.missing = 0            # songs of the set being saved that have no sound chosen
        self.loaded = {}
        self.writable = True
        self.ready = {}             # sound id -> key of the prepared chain
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
            if not (isinstance(found, dict) and isinstance(found.get("sets"), list) and found["sets"]
                    and all(isinstance(group, dict) and isinstance(group.get("name"), str)
                            and isinstance(group.get("items"), list)
                            and all(isinstance(item, dict) and isinstance(item.get("request"), str)
                                    and (item.get("sound") is None or isinstance(item["sound"], str))
                                    for item in group["items"]) for group in found["sets"])):
                raise ValueError("Incomplete setlist")
            self.data = found
        except FileNotFoundError:
            self.data = None
        except (OSError, ValueError):
            self.data = None
            try:
                self.path.rename(self.path.with_name(FILE + ".bad"))
            except OSError:
                self.writable = False
        if self.data is None:
            self.data = {"open": "Set 1", "sets": [{"name": "Set 1", "items": []}]}

    # ---- the sets ----

    def keep(self):
        if not self.writable:
            raise OSError("Could not read setlists.json. The original file has been left alone.")
        write_whole(self.path, json.dumps(self.data, indent=1))

    def names(self):
        return [found["name"] for found in self.data["sets"]]

    def current(self):
        """The set open."""
        for found in self.data["sets"]:
            if found["name"] == self.data.get("open"):
                return found
        self.data["open"] = self.data["sets"][0]["name"]
        return self.data["sets"][0]

    def new_set(self):
        taken = set(self.names())
        number = next(n for n in range(1, len(taken) + 2) if f"Set {n}" not in taken)
        self.data["sets"].append({"name": f"Set {number}", "items": []})
        self.data["open"], self.chosen = f"Set {number}", None
        self.keep()
        self.studio._set()

    def open_set(self, name):
        if name in self.names():
            self.data["open"], self.chosen = name, None
            self.keep()
            self.studio._set()

    def rename(self, name):
        name = " ".join(name.split())[:40]
        if not name or name == self.current()["name"] or name in self.names():
            return False
        self.current()["name"] = self.data["open"] = name
        self.keep()
        self.studio._set()
        return True

    # ---- the songs ----

    def add(self, request):
        """A song at the end of the set; its ideas are asked for in the background, after any still waiting."""
        request = " ".join(request.split())
        if not request:
            return
        self.current()["items"].append({"request": request, "round": None, "sound": None})
        self.keep()
        self.prepare(request)
        self.studio._set()

    def remove(self, index):
        items = self.current()["items"]
        if 0 <= index < len(items):
            gone = items.pop(index)
            if gone["request"] in self.queue:
                self.queue.remove(gone["request"])
            if self.chosen is not None:
                self.chosen = None if self.chosen == index else self.chosen - (index < self.chosen)
            self.keep()
            self.studio._set()

    def move(self, index, to):
        items = self.current()["items"]
        to = max(0, min(len(items) - 1, to))
        if index == to or not 0 <= index < len(items):
            return
        items.insert(to, items.pop(index))
        if self.chosen == index:
            self.chosen = to
        elif self.chosen is not None and min(index, to) <= self.chosen <= max(index, to):
            self.chosen += 1 if to < index else -1
        self.keep()
        self.studio._set()

    def snapshot(self, sound_id):
        """A read-only sound shared by the rows until the store records a change."""
        store = self.studio.store
        revision = store.revisions.get(sound_id, 0)
        if sound_id not in self.loaded or self.loaded[sound_id][0] != revision:
            self.loaded[sound_id] = revision, store.sound(sound_id)
        return self.loaded[sound_id][1]

    def status(self, item, index=None):
        if item.get("sound"):
            try:
                sound = self.snapshot(item["sound"])
            except (OSError, ValueError):
                return "ideas" if item.get("round") else "waiting"
            if index is None:
                index = next((i for i, row in enumerate(self.current()["items"]) if row is item), -1)
            return "saved" if self.confirmed(item, index + 1, sound) else "chosen"
        if item.get("round"):
            return "ideas"
        return "waiting" if item["request"] == self.asking or item["request"] in self.queue else "failed"

    def sound_name(self, item):
        try:
            return self.snapshot(item["sound"]).name if item.get("sound") else ""
        except (OSError, ValueError):
            return ""

    def ahead(self):
        """The songs' chosen sounds in the order the set will reach them: from the song picked (or the first) to
        the end, then the ones before it; at most `READIED`, so that they leave the cache room for what is tried."""
        items = self.current()["items"]
        start = self.chosen if self.chosen is not None and self.chosen < len(items) else 0
        found = []
        for item in items[start:] + items[:start]:
            try:
                sound = self.snapshot(item["sound"]) if item.get("sound") else None
            except (OSError, ValueError):
                sound = None
            if sound is not None and sound.id not in {other.id for other in found}:
                found.append(sound)
                if len(found) == READIED:
                    break
        return found

    def is_ready(self, item):
        """Whether the song's sound is in the unit's cache, a recall away (as far as the desk has been told)."""
        return self.ready.get(item.get("sound")) in self.studio.host.cache_keys

    def parts(self, item):
        """The names of the scenes of the song's sound, in their order: its parts, switched on the unit's
        footswitches. Empty for a sound of one scene, or a song without a sound."""
        try:
            chain = self.snapshot(item["sound"]).chain if item.get("sound") else None
        except (OSError, ValueError):
            return []
        if chain is None:
            return []
        return [label.strip() for label in chain.labels[:chain.scenes] if label.strip()]

    def pick(self, index):
        """The song's sound on the tile: the one chosen for it, or else the first of its ideas. One whose asking
        failed is asked for again."""
        studio = self.studio
        items = self.current()["items"]
        if not 0 <= index < len(items):
            return
        self.chosen = index
        item = items[index]
        if item.get("sound"):
            try:
                studio.put("b", studio.store.sound(item["sound"]), round=item.get("round"))
                return
            except (OSError, ValueError):
                item["sound"] = None
        if item.get("round") and studio.round(item["round"]) is not None:
            studio.go_round(item["round"])
            return
        if self.status(item) == "failed":
            self.prepare(item["request"])
        studio._set(status=f"Ideas for {item['request']} are on their way.")

    def use(self, index=None):
        """The sound on show is the one for the song picked (or this one)."""
        studio = self.studio
        index = self.chosen if index is None else index
        items = self.current()["items"]
        sound = studio.sound(studio.state.side)
        if index is None or not 0 <= index < len(items) or sound is None:
            return
        items[index]["sound"] = sound.id
        self.keep()
        studio._set(status=f"{sound.name} is the sound for {items[index]['request']}.")

    # ---- asking for ideas, one song at a time ----

    def prepare(self, request):
        if request not in self.queue and request != self.asking:
            self.queue.append(request)
        self.next()

    def next(self):
        if self.asking is not None or not self.queue:
            return
        request = self.asking = self.queue.pop(0)

        def arrived(record):
            self.asking = None
            for found in self.data["sets"]:
                for item in found["items"]:
                    if item["request"] == request and not item.get("round"):
                        item["round"] = record["id"]
            self.keep()
            self.studio._set()
            self.next()

        def missed(error):
            self.asking = None
            self.studio._set()
            self.next()

        # The player asked by adding the song: the call is theirs, answered without taking over the tile. Each
        # idea is the whole song in one preset, its parts as scenes.
        self.studio.asking.new_round(request, quiet=True, stage=True, then=arrived, missed=missed)

    # ---- levels across the set ----

    def signature(self, found):
        rows = []
        for item in found["items"]:
            if item.get("sound"):
                sound = self.snapshot(item["sound"])
                rows.append([sound.id, sound.chain.audio_key(), dict(sound.knobs)])
        return {"songs": rows, "phrase": self.studio.phrase_key(), "reference": self.studio.media_reference}

    def matched(self):
        found = self.current()
        if not isinstance(found.get("levels"), dict):
            return False
        try:
            return "lufs" in found["levels"] and found["levels"].get("verified") == self.signature(found)
        except (OSError, ValueError):
            return False

    def match_levels(self):
        """Measure the first parts, then verify the proposed copies in every scene before changing any song."""
        from lab.tools.levels import plan, with_volume

        studio, found = self.studio, self.current()
        chosen = [item for item in found["items"] if item.get("sound")]
        if len(chosen) < 2:
            studio.say("Choose sounds for two songs or more first.")
            return
        if studio.phrase is None:
            studio.say("Record or choose a phrase first.")
            return
        if self.saving is not None or "set levels" in studio.doing or studio._input_held():
            return
        try:
            sounds = [studio.store.sound(item["sound"]) for item in chosen]
            signature = self.signature(found)
        except (OSError, ValueError):
            studio.fault("A chosen sound could not be read. Choose it again.")
            return
        dry = studio.phrase[1]
        reference = studio.media_reference
        studio.stop()
        studio.ear.lent()

        def current():
            rows = [item for item in found["items"] if item.get("sound")]
            if (found is self.current() and len(rows) == len(chosen) and all(a is b for a, b in zip(rows, chosen))
                    and self.signature(found) == signature):
                return True
            studio.say("The set or phrase changed. Match levels again.")
            return False

        def measure(copies, checking, done):
            targets = {(i, scene): (sound.chain, sound.knobs)
                       for i, sound in enumerate(copies)
                       if not checking or sound.id != sounds[i].id
                       for scene in range(max(1, sound.chain.scenes_in_use()))}
            if not targets:
                done({})
                return
            studio.begin("set levels", "Checking every scene…" if checking else "Measuring the songs’ levels…")
            studio.later(studio.host.call("lab.tools.levels.measure_set", targets, dry), done,
                         studio._failed, doing="set levels")

        def measured(readings):
            if not current():
                return
            try:
                first = {i: dict(readings[i, 0]) for i in range(len(sounds))}
                for (i, scene), record in readings.items():
                    if record["clipped"]:
                        studio.fault(f"{chosen[i]['request']}, scene {scene + 1} clipped. Lower its level first.")
                        return
                    first[i]["true_peak_db"] = max(first[i]["true_peak_db"], record["true_peak_db"])
                planned = plan(first, target_lufs=reference["lufs"] if reference else None)
            except ValueError as error:
                studio.fault(str(error))
                return
            copies = []
            for row in planned["rows"]:
                i, trim = row["name"], row["trim_db"]
                title = chosen[i]["request"]
                if trim is None:
                    studio.fault(f"{title} could not be measured. {row['issue']}")
                    return
                sound = sounds[i]
                chain, applied = with_volume(sound.chain, trim)
                if abs(applied - trim) > .11:
                    studio.fault(f"{title} needs {trim:+.1f} dB. Only {applied:+.1f} dB fits.")
                    return
                if applied:
                    from lab.sound.sounds import Sound

                    sound = Sound(sound.name, chain, {"kind": "revised", "from": sound.id,
                                                      "request": f"Level matched in {found['name']}"},
                                  parent=sound.id, knobs=dict(sound.knobs), explanation=sound.explanation)
                copies.append(sound)

            def verified(results):
                if not current():
                    return
                target = planned["planned_base_lufs"]
                for (i, scene), result in {**readings, **results}.items():
                    if (result["clipped"] or result["true_peak_db"] > planned["true_peak_ceiling_dbtp"] + .01 or
                            (scene == 0 and (result["lufs"] is None or abs(result["lufs"] - target) > 1.))):
                        title = chosen[i]["request"]
                        studio.fault(f"{title}, scene {scene + 1} did not verify. Check its level and try again.")
                        return
                changed = {}
                for old, copy in zip(sounds, copies):
                    if old.id != copy.id:
                        studio.store.save(copy)
                        changed[old.id] = copy.id
                for item, copy in zip(chosen, copies):
                    item["sound"] = copy.id
                found["levels"] = {"verified": self.signature(found), "lufs": target}
                self.keep()
                sides = {side: changed[getattr(studio.state, side)] for side in ("a", "b")
                         if getattr(studio.state, side) in changed}
                if sides:
                    studio._set(**sides, revision=studio.state.revision + 1)
                studio._show()
                studio.say(f"First parts verified at {target:.1f} LUFS. Scene peaks checked.")

            measure(copies, True, verified)

        measure(sounds, False, measured)

    # ---- the set on the unit ----

    def preset_name(self, number, item):
        title = re.sub(r'[\\/:*?"<>|]+', ' ', item["request"])
        return f"{number:02d} {' '.join(title.split()) or 'Song'}"[:NAME_LENGTH].rstrip()

    def confirmed(self, item, number, sound):
        receipt = item.get("receipt")
        if not isinstance(receipt, dict) or not isinstance(receipt.get("slot"), dict):
            return None
        return (receipt.get("sound") == sound.id and receipt.get("knobs") == sound.knobs
                and receipt.get("chain") == sound.chain.slot_key()
                and receipt.get("name") == self.preset_name(number, item) and receipt.get("slot"))

    def save_set(self):
        """Freeze the batch. Resume a partial save only while the confirmed slots still match."""
        studio = self.studio
        if self.saving is not None or "set levels" in studio.doing or studio._input_held():
            return
        found = self.current()
        batch = []
        for number, item in enumerate(found["items"], 1):
            if not item.get("sound"):
                continue
            try:
                sound = studio.store.sound(item["sound"])
            except (OSError, ValueError):
                studio.fault(f"Choose a sound again for {item['request']}. Nothing saved.")
                return
            batch.append((number, item, sound))
        if not batch:
            studio.say("Choose a sound for a song first (✓ on its line).")
            return
        self.saving = []
        self.missing = len(found["items"]) - len(batch)
        self.batch_name = found["name"]
        self.saved_slots = []

        def checked(directory):
            folder, slots = directory
            free = [position for position, name in slots.items() if not name]
            for number, item, sound in batch:
                name = self.preset_name(number, item)
                slot = self.confirmed(item, number, sound)
                if (slot and slot.get("folder_key") == folder and slots.get(slot.get("position")) == name
                        and not self.saving and (not self.saved_slots or slot["position"] > self.saved_slots[-1])):
                    self.saved_slots.append(slot["position"])
                else:
                    self.saving.append((name, item, sound))
            if (len(free) < len(self.saving) or
                    (self.saving and self.saved_slots and min(free) <= self.saved_slots[-1])):
                self.saving = None
                studio.fault("Make room in the Tone Lab setlist for the remaining songs, in order.")
                return
            self._save_next()

        studio.begin("set check", "Checking free slots…")
        studio.later(studio.host.call("save_slots"), checked, self._stop_saving, doing="set check")

    def _save_next(self):
        studio = self.studio
        if not self.saving:
            self.saving = None
            left = f" {self.missing} without a sound yet." if self.missing else ""
            slots = ", ".join(str(p + 1) for p in self.saved_slots)
            studio.say(f"{self.batch_name} · {len(self.saved_slots)} saved · Tone Lab {slots}.{left}")
            return
        name, item, sound = self.saving.pop(0)

        def saved(slot):
            self.saved_slots.append(slot["position"])
            item["receipt"] = {"sound": sound.id, "name": name, "slot": slot, "knobs": sound.knobs,
                               "chain": sound.chain.slot_key()}
            try:
                self.keep()
            except OSError as error:
                self._stop_saving(error)
                return
            self._save_next()

        studio.save(name, batch_sound=sound, then=saved, missed=self._stop_saving)

    def _stop_saving(self, error):
        self.saving = None
        self.studio.fault(f"{len(self.saved_slots)} confirmed. {error}")
