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
        self.failed = set()         # requests whose asking failed
        self.chosen = None          # the index of the song picked in the set open
        self.saving = None          # the songs still to save, while the set is being saved
        self.missing = 0            # songs of the set being saved that have no sound chosen
        self.ready = set()          # ids of sounds the unit's cache holds, as the engine said
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
            self.data = found if isinstance(found, dict) and isinstance(found.get("sets"), list) else None
        except FileNotFoundError:
            self.data = None
        except (OSError, ValueError):
            self.data = None
            try:
                self.path.replace(self.path.with_name(FILE + ".bad"))
            except OSError:
                pass
        if self.data is None:
            self.data = {"open": "Set 1", "sets": [{"name": "Set 1", "items": []}]}

    # ---- the sets ----

    def keep(self):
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

    def status(self, item):
        if item.get("sound"):
            try:
                sound = self.studio.store.sound(item["sound"])
            except (OSError, ValueError):
                return "ideas" if item.get("round") else "waiting"
            return "saved" if sound.saved else "chosen"
        if item.get("round"):
            return "ideas"
        return "failed" if item["request"] in self.failed else "waiting"

    def sound_name(self, item):
        try:
            return self.studio.store.sound(item["sound"]).name if item.get("sound") else ""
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
                sound = self.studio.store.sound(item["sound"]) if item.get("sound") else None
            except (OSError, ValueError):
                sound = None
            if sound is not None and sound.id not in {other.id for other in found}:
                found.append(sound)
        return found[:READIED]

    def is_ready(self, item):
        """Whether the song's sound is in the unit's cache, a recall away (as far as the desk has been told)."""
        return bool(item.get("sound")) and item["sound"] in self.ready

    def parts(self, item):
        """The names of the scenes of the song's sound, in their order: its parts, switched on the unit's
        footswitches. Empty for a sound of one scene, or a song without a sound."""
        try:
            chain = self.studio.store.sound(item["sound"]).chain if item.get("sound") else None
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
        if item["request"] in self.failed:
            self.failed.discard(item["request"])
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
            self.failed.add(request)
            self.studio._set()
            self.next()

        # The player asked by adding the song: the call is theirs, answered without taking over the tile. Each
        # idea is the whole song in one preset, its parts as scenes.
        self.studio.asking.new_round(request, quiet=True, stage=True, then=arrived, missed=missed)

    # ---- levels across the set ----

    def matched(self):
        """Whether the songs' sounds are the ones whose levels were matched last (and there are two or more)."""
        found = self.current()
        sounds = [item["sound"] for item in found["items"] if item.get("sound")]
        return len(sounds) >= 2 and found.get("levels", {}).get("sounds") == sounds

    def match_levels(self):
        """Play every song's chosen sound silently through the unit, measure how loud each is (integrated
        loudness and true peak, `levels.measure_sounds`), and bring them to one loudness (`levels.plan`): the
        music reference's when one is set, otherwise the quietest song's, never past a true peak of −3 dBTP. Each
        trim is written into the song's sound the way the volume is (`levels.with_volume`: the output faders, then
        a clean trim at the end; never the amp), as a new version of it, which becomes the song's."""
        from lab.tools.common import heard_chain

        studio = self.studio
        found = self.current()
        chosen = [(index, item) for index, item in enumerate(found["items"]) if item.get("sound")]
        if len(chosen) < 2:
            studio.say("Choose sounds for two songs or more first.")
            return
        if studio.phrase is None:
            studio.say("Record or choose a phrase first: the songs are measured by playing it through them.")
            return
        sounds = {}
        for index, item in chosen:
            try:
                sounds[str(index)] = studio.store.sound(item["sound"])
            except (OSError, ValueError):
                continue
        reference = studio.media_reference
        studio.stop()
        studio.begin("set levels", f"Measuring the {len(sounds)} songs' levels, silently…")
        studio.ear.lent()

        def measured(readings):
            from lab.tools.levels import plan

            try:
                planned = plan({name: {"lufs": record.get("lufs"), "true_peak_db": record.get("true_peak_db"),
                                       "clipped": record.get("clipped")} for name, record in readings.items()},
                               target_lufs=reference["lufs"] if reference else None)
            except ValueError as error:
                studio.fault(f"The set's levels could not be matched: {error}")
                return
            self.apply_levels(found, sounds, planned)

        studio.later(studio.host.call("lab.tools.levels.measure_sounds",
                                      {name: heard_chain(sound) for name, sound in sounds.items()},
                                      studio.phrase[1]),
                     measured, lambda error: studio.fault(f"The set's levels could not be measured: {error}"),
                     doing="set levels")

    def apply_levels(self, found, sounds, planned):
        from lab.sound.sounds import Sound
        from lab.tools.levels import with_volume

        studio = self.studio
        items, short, skipped, shown = found["items"], [], [], False
        for row in planned["rows"]:
            index = int(row["name"])
            sound = sounds[row["name"]]
            title = items[index]["request"]
            if row.get("trim_db") is None:
                skipped.append(f"{title} ({row.get('issue', 'not measured')})")
                continue
            chain, applied = with_volume(sound.chain, row["trim_db"])
            if abs(applied - row["trim_db"]) >= .5:
                short.append(title)
            if not applied:
                continue
            copy = Sound(sound.name[:24], chain, {"kind": "revised", "from": sound.id,
                                                   "request": f"Level matched in {found['name']}"},
                         parent=sound.id, knobs=dict(sound.knobs), explanation=sound.explanation)
            studio.store.save(copy)
            items[index]["sound"] = copy.id
            for side in ("a", "b"):
                if getattr(studio.state, side) == sound.id:
                    studio.put(side, copy)
                    shown = True
        if not shown:
            studio._show()                  # measuring used the unit: the sound on show goes back on it
        found["levels"] = {"sounds": [item["sound"] for item in items if item.get("sound")],
                           "lufs": planned["planned_base_lufs"]}
        self.keep()
        said = f"The set's songs now play at {planned['planned_base_lufs']:.0f} LUFS."
        if planned.get("lowered_for_headroom"):
            said += " Lower than asked, so that none passes the true-peak ceiling."
        if short:
            said += f" {', '.join(short)} could not be raised that far without passing the unit's ceiling."
        if skipped:
            said += f" Left as they are: {'; '.join(skipped)}."
        studio.say(said)

    # ---- the set on the unit ----

    def preset_name(self, number, item):
        return f"{number:02d} {item['request']}"[:NAME_LENGTH]

    def save_set(self):
        """Every song with a sound chosen saved to the Tone Lab setlist, in the set's order, each named with its
        place in the set and the song. A song without a sound is passed over, and said."""
        items = self.current()["items"]
        ready = [(number, item) for number, item in enumerate(items, 1) if item.get("sound")]
        if not ready:
            self.studio.say("Choose a sound for a song first (✓ on its line).")
            return
        missing = len(items) - len(ready)
        self.saving = list(ready)
        self.missing = missing
        self._save_next()

    def _save_next(self):
        studio = self.studio
        if not self.saving:
            self.saving = None
            left = f" {self.missing} without a sound yet." if self.missing else ""
            studio.say(f"The set {self.current()['name']} is on the Quad Cortex, in order.{left}")
            return
        number, item = self.saving.pop(0)
        try:
            sound = studio.store.sound(item["sound"])
        except (OSError, ValueError):
            self._save_next()
            return
        studio.save(self.preset_name(number, item), sound_id=sound.id, then=self._save_next,
                    missed=self._stop_saving)

    def _stop_saving(self, error):
        self.saving = None
