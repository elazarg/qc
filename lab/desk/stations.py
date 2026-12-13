"""The line: the sound on one side listened to as it leaves each block of its chain, silently, while the unit is
free (docs/KITCHEN.md, "The line").

    stations = Stations(ear)             # the studio's listening (`Listening`) holds one
    stations.walk = "b"                  # the side whose line is wanted (the kitchen sets it while on show), or None
    stations.known(sound)                # what was heard as it leaves each block, in the chain's order (None: not yet)
    stations.ask(sound, index)           # listen to that one first, as soon as the unit is free

Each block's cut of the chain (`chain.stations`: every later block switched off) is listened to as any sound is
(`lab.hearing.listen`, with the sound's Shape knobs when it has any), and what was measured is kept by what it
was measured on: the take and its part, the cut's digest, the scene and the knobs. Cuts that sound alike share
what was heard, so after a change only the blocks from the change on are listened to again. The last block's
cut is the sound itself, which is listened to anyway: what was heard of it is taken from there.

What is kept goes in `line.json` in the data folder, the newest `KEPT`; a file that cannot be read is left as it
is and nothing is written over it.
"""

import json

from lab.sound.chain import stations as cut

KEPT = 400
FILE = "line.json"


class Stations:
    def __init__(self, ear):
        self.ear, self.studio = ear, ear.studio
        self.walk = None            # the side whose line is listened to while the unit is free
        self.asked = None           # (sound id, index) the player asked to have listened to first
        self.listening = None       # (sound id, index) of the listen in flight
        self.path = self.studio.folder / FILE
        self.writable = True
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
            self.heard = dict(found) if isinstance(found, dict) else {}
        except FileNotFoundError:
            self.heard = {}
        except (OSError, ValueError):
            self.heard, self.writable = {}, False

    # ---- what is known ----

    def key(self, sound, chain):
        phrase, _, scene = self.ear.playing_as(sound)
        knobs = ",".join(f"{name}={value:g}" for name, value in sorted(sound.knobs.items()))
        return f"{phrase}|{chain.audio_key()}|{scene}|{knobs}"

    def known(self, sound):
        """What was heard of `sound` as it leaves each block, in the chain's order: a record as `Heard.to_record`
        makes it, one with "failed" when it could not be listened to, or None when it has not been yet."""
        found = []
        places = cut(sound.chain)
        for index, (_, _, _, chain) in enumerate(places):
            record = self.heard.get(self.key(sound, chain))
            if record is None and index == len(places) - 1:
                record = self.ear.evidence(sound)           # the sound itself, heard as any sound on show is
                if record is None and (heard := self.ear.heard(sound)) is not None and "failed" in heard:
                    record = heard
            found.append(record)
        return found

    def on_show(self):
        """What listening along the line depends on: a change of it is a reason to look again."""
        side = self.walk
        sound = self.studio.sound(side) if side and not self.studio.state.blind else None
        return side, sound and sound.id, sound and sound.chain.audio_key(), sound and tuple(sorted(sound.knobs.items())), \
            self.asked

    def next(self):
        """The next block to listen at, as (sound, index), or None: the one asked for first, then the line of the
        side walked, from the guitar on."""
        studio = self.studio
        if self.walk is None or studio.state.blind:
            return None
        sound = studio.sound(self.walk)
        if sound is None:
            return None
        known = self.known(sound)
        if self.asked and self.asked[0] == sound.id and self.asked[1] < len(known) and known[self.asked[1]] is None:
            return sound, self.asked[1]
        self.asked = None
        return next(((sound, index) for index, record in enumerate(known) if record is None), None)

    def ask(self, sound, index):
        """The player asked to hear what this block does: it is listened to before the rest, as soon as the unit is
        free, without waiting for the quiet that listening by itself waits for."""
        self.asked = (sound.id, index)
        self.ear.settled = None

    # ---- listening ----

    def listen(self, sound, index):
        """Listen, silently, to `sound` as it leaves the block at `index`, and keep what was measured."""
        studio, ear = self.studio, self.ear
        row, column, block, chain = cut(sound.chain)[index]
        key = self.key(sound, chain)
        _, _, scene = ear.playing_as(sound)
        name = "a block" if studio.state.blind else f"the {block.name}"
        ear.hearing, ear.borrowed = sound.id, True
        self.listening = (sound.id, index)
        ear.leave_guitar()
        studio.begin("listen", f"Listening along the line, after {name}, silently…")

        def done():
            ear.hearing = self.listening = None
            if self.asked == (sound.id, index):
                self.asked = None

        def heard(result):
            done()
            self.keep(key, result.to_record())
            studio._set()

        def failed(error):
            done()
            kind = getattr(error, "kind", "")
            from lab.desk.listening import NOT_THE_SOUND, STOPPED

            if kind in NOT_THE_SOUND:
                if kind not in STOPPED:
                    ear.turned_away(kind, error)
                return
            self.keep(key, {"failed": str(error)})
            studio.fault(f"Could not listen after {name}: {error}")

        if sound.knobs:
            call = studio.host.call("hear_shaped", chain, dict(sound.knobs), studio.phrase[1], scene,
                                    interrupt=studio.live)
        else:
            call = studio.host.call("hear", chain, studio.phrase[1], scene, interrupt=studio.live)
        studio.later(call, heard, failed, doing="listen")

    def keep(self, key, record):
        self.heard.pop(key, None)
        self.heard[key] = record
        while len(self.heard) > KEPT:
            self.heard.pop(next(iter(self.heard)))
        if not self.writable:
            return
        part = self.path.with_name(self.path.name + ".part")
        part.write_text(json.dumps(self.heard), encoding="utf-8")
        part.replace(self.path)
