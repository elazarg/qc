"""Everything the app does with the unit during a session, in one place, in order.

The engine holds the unit for the session. It is driven by a single caller,
one command at a time (the desk talks to it through `host.py`, which runs it
in a process of its own so that a driver failure cannot take the desk down).

Playing (the resting mode), one sound is on the unit, put there by `present` the quickest way: a change
written in place into the slot the unit is on, a recall from the cache, or a build played from the build slot
and stored into the cache later (`keep`), while the guitar is idle (docs/PLAYING_FIRST.md).

Comparing, two sounds, A and B, are compared on one preset when each fits in two rows:
A on rows 1 and 2, B on rows 3 and 4. Each pair of rows has its own two
processors, so two sounds that each fit alone always fit together, and
switching between them is moving the input from one row to the other, about
20 ms, where recalling another preset takes seconds. The pair is built once
and kept in the cache, like any chain. A sound that needs more than two rows
or has an expression or stomp assignment is compared by recalling its own slot.

Every change follows the unit's rules (see `unit.py`): the output level and
mute of a row are set before its input is connected, nothing is written to a
preset the player has selected on the unit, and the player's preset is given
back when the session ends, or after a crash when the app next starts.
"""

from dataclasses import replace
from time import monotonic

from qc_mcp import leveling

from lab.sound import catalog
from lab.sound.chain import INTERNAL, MULTI_OUT, Chain, Row, differences, routed
from lab.hearing.listen import RoundTripChanged, calibrate, calibration, check_replay, listen
from lab.qc import native, trace, versions
from lab.qc.rig import Rig, held_silent
from lab.qc.slots import cache_name
from lab.qc.unit import CEILING_DB, Moved, same_slot

USB_IN = 12
PHRASE_MODES = ("phrase", "once")   # the phrase round and round, or once through; "guitar" is the guitar input
PREVIEW_DB = -12.     # the level of a sound nobody has measured yet
MUTE, VOLUME = catalog.LANE_MUTE, catalog.LANE_VOLUME


def rows_used(chain):
    return [r for r, row in enumerate(chain.rows) if row.blocks or row.inlet or row.split]


def fits_two_rows(chain):
    used = rows_used(chain)
    return not used or max(used) <= 1


def place(chain, at):
    """The chain moved down to start at row `at` (0 or 2). Only a chain on rows 0 and 1 can move."""
    if at == 0:
        return chain
    rows = (Row(), Row()) + tuple(chain.rows[:2])
    return replace(chain, rows=rows)


def pair(a, b):
    """A on rows 0 and 1, B on rows 2 and 3, as one preset. Scenes are A's."""
    rows = tuple(a.rows[:2]) + tuple(place(b, 2).rows[2:])
    return Chain(rows, a.labels)


SMALL_CHANGE = 2        # blocks added, removed or replaced: fewer than this is quicker in place than a recall
SNAPSHOTS = 64          # sounds whose every value, as the unit held them, is kept for writing them back in place


def _rebuilt(here, there):
    """How many blocks (and splits) differ in kind between two chains: what writing one over the other rebuilds."""
    return sum((a.model if a else 0) != (b.model if b else 0)
               for now, want in zip(here.rows, there.rows) for a, b in zip(now.cells, want.cells)) + sum(
        now.split != want.split for now, want in zip(here.rows, there.rows))


def _covers(here, there):
    """Whether `there` states every value `here` states, block by block where both have the same model: written
    over `here` in place, nothing of it is left over."""
    for now, want in zip(here.rows, there.rows):
        if not set(dict(now.mixer)) <= set(dict(want.mixer)) or not set(dict(now.splitter)) <= set(dict(want.splitter)):
            return False
        for a, b in zip(now.cells, want.cells):
            if a is not None and b is not None and a.model == b.model and (
                    not set(a.values) <= set(b.values) or a.expression != b.expression or a.stomp != b.stomp):
                return False
    return True


class Engine:
    def __init__(self, unit, slots, audio, *, physical_input=1):
        self.unit, self.slots, self.audio = unit, slots, audio
        self.rig = Rig(unit, slots)
        self.physical_input = physical_input
        self.sides = {"a": None, "b": None}     # the chains being compared, without knob moves
        self.knobs = {"a": {}, "b": {}}         # stored values each side's knobs have changed: {(row, col, index): value}
        self.wanted = {"a": None, "b": None}    # each side's knob positions as last asked: (values, scene)
        self.on_unit = None                     # comparing by recall: the side whose preset the unit holds
        self.bases = {"a": None, "b": None}     # each side as the unit holds it, every value stated, from row 0
        # What each side is played at, in dB against the sound's own output gain (a preset's authored levels
        # are kept; matching and listening move them together).
        self.levels = {"a": PREVIEW_DB, "b": PREVIEW_DB}
        self.shown = None                       # what is on the unit now: (how, slot, what it holds), how being
                                                # "pair", "recall" (A and B each on its own) or "single" (`present`)
        self.active, self.mode, self.loop = "a", None, None
        self.loop_phrase = None                 # the audio the loop is playing
        self.connected = False                  # an input was connected by something other than play
        self.visited = None                     # a preset of the player's the app itself moved the unit to
        self.chosen_scene = None                # the scene heard, kept across making ready and recalling
        self.borrowed = None
        self.offset = None
        self.asked, self.peak_limits, self.listening = {}, {}, None
        self.single = False                     # one sound to play (`present`), not A and B side by side (`show`)
        self.present_chain = None               # the sound put up to play, as asked
        self.snapshots = {}                     # digest -> a sound as the unit held it, every value stated
        self.watch_strings = False              # the dry guitar is watched while the guitar plays (`play`)
        self.dry_channel = None                 # the USB channel of the dry guitar, once read
        self.usb_routing = None                 # the last USB dry/wet value read during sound check

    # ---- the session ----

    def open(self):
        """Give back anything a crash left borrowed, then note the player's preset before anything else is loaded."""
        recovered = self.slots.recover()
        self.slots.refresh()
        self.slots.may_leave()                  # unsaved edits on the player's preset: wait, touch nothing
        self.borrowed = self.slots.note_borrowed()
        self.offset = calibration(self.slots.folder, self.unit.firmware)
        return {"recovered": recovered, "borrowed": self.borrowed, "calibrated": self.offset is not None,
                "firmware": self.unit.firmware}

    def close(self):
        self.quiet()
        if self.borrowed is not None:
            self.slots.give_back(self.borrowed, also=self.visited)
            self.borrowed = None

    # ---- what is shown ----

    def show(self, a, b, *, stop=None):
        """Make A and B ready to play. Returns how they are compared: "pair" or "recall"."""
        self.quiet()
        self.single, self.present_chain = False, None
        for side, chain in (("a", a), ("b", b)):
            if chain != self.sides[side]:
                self.wanted[side] = None        # another sound: its knobs are asked for again
        self.sides = {"a": a, "b": b}
        self.knobs = {"a": {}, "b": {}}
        self.on_unit = None
        both = [chain for chain in (a, b) if chain is not None]
        if all(fits_two_rows(chain) and not chain.performance_controls and not chain.native_only for chain in both):
            combined = pair(a or Chain(), b or Chain())
            slot, held = self.rig.ready(combined, stop=stop)
            self.shown = ("pair", slot, held)
            for side, first in (("a", 0), ("b", 2)):
                self.bases[side] = Chain(held.rows[first:first + 2], held.labels) if self.sides[side] else None
            return "pair"
        for side in ("a", "b"):
            if self.sides[side] is not None:
                slot, held = self.rig.ready(self.sides[side], stop=stop)
                self.bases[side] = held
                self.on_unit = side
        self.shown = ("recall", None, None)
        return "recall"

    # ---- one sound, to play (docs/PLAYING_FIRST.md) ----

    def present(self, side, chain, *, revision=False, stop=None, initial=None, background=False, requested_at=None):
        """Put the sound on one side on the unit to be played, the quickest way there is, and keep playing what
        was playing. Returns how: "same", "in place", "recall" or "build".

        - In place, only for a `revision` (a change to the sound on the unit, or going back from one): the
          difference is written into the slot the unit is on (one of the app's), with the guitar left connected
          on every row whose blocks stay. Taken when the new sound was on the unit before (its every value is
          known: `snapshots`) or states every value the one on the unit states, and the change is small or the
          sound is not cached.
        - Otherwise another sound: the one on the unit is stored into the cache first if it is not there yet
          (`keep`), so that coming back to it is a recall; then the new one's cache slot is recalled, or it is
          built on the build slot and played from there."""
        started = monotonic()
        if chain != self.sides[side]:
            self.wanted[side] = None
        self.sides[side] = chain
        self.single = True
        digest = chain.slot_key()
        here = self.present_chain if self._presenting() else None
        known = self.snapshots.get(digest)
        cached = self.slots.cached(digest) is not None
        if here is not None and here == chain:
            how = "same"
            held = self.unit.read()
        elif (revision and here is not None and not chain.native_only and here.source_grid == chain.source_grid
              and (known is not None or _covers(here, chain)) and (not cached or _rebuilt(here, chain) < SMALL_CHANGE)):
            how = "in place"
            held = self.unit.read()
            base = known or held_silent(chain)
            # Values the Shape knobs moved go back to the sound's own where the new sound does not state them.
            before = self.bases.get(self.on_unit)
            for (row, column, index) in self.knobs.get(self.on_unit, {}):
                block, was = base.block(row, column), before.block(row, column) if before else None
                if (index is not None and block is not None and was is not None and block.model == was.model
                        and index not in block.values and index in was.values):
                    base = base.with_block(row, column, block.set(index, was.values[index]))
            target = replace(base, rows=tuple(replace(want, inlet=now.inlet, outlet=now.outlet, output=now.output)
                                              for want, now in zip(base.rows, held.rows)))
            held = self.unit.apply(target, current=held, stop=stop, preserve_scene=True)
        else:
            if here is not None:
                self._store_present()           # leaving it: coming back is then a recall
            if cached:
                slot, held = self.rig.ready(chain, stop=stop, background=background)
                how = "recall" if self.rig.recalled else "build"
            else:
                slot, held = self.rig.build(chain, stop=stop, store=False, background=background)
                how = "build"
        self.present_chain, self.on_unit, self.active = chain, side, side
        self.shown = ("single", self.unit.slot, held)
        own = held_silent(chain)
        if how == "same" and known is not None:
            self.bases[side] = known
        else:
            self.bases[side] = replace(held, rows=tuple(replace(row, inlet=0, output=mine.output)
                                                        for row, mine in zip(held.rows, own.rows)))
            self.knobs[side] = {}
        self.snapshots.pop(digest, None)
        self.snapshots[digest] = self.bases[side]
        while len(self.snapshots) > SNAPSHOTS:
            self.snapshots.pop(next(iter(self.snapshots)))
        if initial is not None:
            level, limit, self.chosen_scene, knobs = initial
            self._set_level(side, level, limit)
            if knobs or self.knobs.get(side):
                self.turn(side, knobs)
            self._keep_scene()
        if self.mode is not None:
            self._play(side, self.mode, None)
        ready = monotonic()
        trace.event(self.unit.device, "present", path=how, ready_seconds=round(ready - (requested_at or started), 4),
                    engine_seconds=round(ready - started, 4), playing=self.mode)
        return how

    def _presenting(self):
        """Whether the unit is on the app's slot that holds the sound put up to play (`present`)."""
        return (self.single and self.present_chain is not None and self.shown is not None
                and self.shown[0] == "single" and self._on_ours())

    def keep(self):
        """Store the sound on the unit into a cache slot, when it was built or changed in place and is not cached:
        coming back to it is then a recall. Done while the guitar is idle (it takes the guitar off for a moment);
        never while the phrase plays. Returns whether it stored."""
        if not self.single or not self.shown or self.mode in PHRASE_MODES or self._playing_now():
            return False
        if not self._presenting():
            raise Moved("The player selected another preset.")
        mode, side = self.mode, self.on_unit
        if not self._store_present():
            return False
        if mode is not None:
            self._play(side, mode, None)
            if self.wanted[side] is not None and self.wanted[side][0]:
                self.turn(side, *self.wanted[side])
        return True

    def _playing_now(self):
        watch = self.audio.watching
        return watch is not None and watch.quiet_for() < 1.

    def cache(self, chain, *, stop=None):
        """Build a sound that is not on show into a cache slot, so that putting it up later is a recall (the songs of
        a set, docs/PLAYING_FIRST.md). The sound being played is stored first if it is not cached, and recalled
        after, as `keep` leaves it; a stop ends the build and still brings it back. Only while one sound is played
        alone, never while the phrase plays. Returns whether the sound is in the cache now."""
        from lab.hearing.audio import Played

        if not self.single or self.mode in PHRASE_MODES or self.shown is None:
            return False
        if not self._presenting():
            raise Moved("The player selected another preset.")
        if self.slots.cached(chain.slot_key()) is not None:
            return True
        engine = self

        class Interrupted:
            def is_set(self):
                if engine._playing_now():
                    raise Played("The guitar was played.")
                return stop is not None and stop.is_set()

        cancel = Interrupted()
        if cancel.is_set():
            from lab.qc.unit import Stopped

            raise Stopped("Stopped.")
        presented, side = self.present_chain, self.on_unit
        if chain == presented:
            self.keep()
            return self.slots.cached(chain.slot_key()) is not None
        self._store_present()
        try:
            self.rig.build(chain, stop=cancel, background=True)
        finally:
            # Never recall over a preset selected during the build, including on cancellation.
            self.unit.guard()
            self.shown = None
            self.present(side, presented, background=True)
            if self.wanted[side] is not None and self.wanted[side][0]:
                self.turn(side, *self.wanted[side])
        return True

    def _store_present(self):
        """Store the sound on the unit into a cache slot when it is not cached, its inputs disconnected. The unit is
        left on that slot, silent. Returns whether it stored."""
        chain = self.present_chain
        if self.slots.cached(chain.slot_key()) is not None:
            return False
        digest, side = chain.slot_key(), self.on_unit
        held = self.unit.read()
        base = self.bases[side]
        silent = replace(base, rows=tuple(replace(row, inlet=0, outlet=now.outlet)
                                          for row, now in zip(base.rows, held.rows)))
        self.connected = True
        self.unit.apply(silent, current=held)
        self.slots.refresh()
        target = self.slots.place_for(digest)
        self.slots.claim(target, cache_name(digest))
        stored = self.unit.store(target, cache_name(digest))
        if not differences(stored, held_silent(chain)):
            self.slots.remember(digest, target)
        self.shown = ("single", target, stored)
        self.knobs[side] = {}
        return True

    def _own_db(self, side, row):
        """A row's own output gain in the sound as the unit holds it, in dB (0 when the sound leaves it unset);
        eight of them when it differs by scene."""
        base = self.bases.get(side)
        if base is None or row >= len(base.rows):
            return 0.
        value = dict(base.rows[row].output).get(VOLUME)
        if isinstance(value, tuple):
            return tuple(leveling.db_of(item) for item in value)
        return leveling.db_of(value) if isinstance(value, (int, float)) else 0.

    def _level(self, side, row):
        """A row's output volume while the side is heard: its own, by scene where it differs, plus the side's."""
        own = self._own_db(side, row)
        if isinstance(own, tuple):
            return tuple(leveling.norm_of(db + self.levels[side]) for db in own)
        return leveling.norm_of(own + self.levels[side])

    def _own_mute(self, side, row):
        """A row's own mute in the sound as the unit holds it: a lane its author muted stays muted when heard."""
        base = self.bases.get(side)
        if base is None or row >= len(base.rows):
            return 0.
        value = dict(base.rows[row].output).get(MUTE)
        return value if value is not None else 0.

    def _on_shown(self):
        """Whether the unit is on the slot A and B were made ready on."""
        return (self.shown is not None and self.shown[1] is not None
                and same_slot(self.unit.position(), self.shown[1]))

    def _first_row(self, side):
        return 0 if side == "a" or self.shown[0] != "pair" else 2

    def _rows(self, side):
        first = self._first_row(side)
        return (first, first + 1)

    # ---- playing ----

    def play(self, side, mode, phrase=None, strings=None, prepared=False):
        """Hear one side: from the guitar (`mode` "guitar") or from the recorded phrase ("phrase"). With `strings`,
        the dry guitar is watched while the guitar plays, so that `watch` can say how long the strings have been
        quiet; it holds until a play says otherwise."""
        if strings is not None:
            self.watch_strings = strings
        if prepared and self.mode == mode and side == self.active and self._presenting():
            self._loop(mode, phrase)
            self._strings(mode)
            return {"side": side, "mode": mode}
        if self.shown is not None and self.shown[0] == "pair" and not self._on_shown():
            self.shown = None           # the unit is elsewhere: the prepared A/B rows are not there to route
        if self.single and self.sides[side] is not None and (side != self.on_unit or not self._presenting()):
            self.present(side, self.sides[side])         # the other sound, or listening used the unit meanwhile
        if self.shown is None:
            if not any(self.sides.values()):
                raise RuntimeError("Nothing is ready to play.")
            self.show(self.sides["a"], self.sides["b"])   # Listening or saving used the unit meanwhile.
        if self.shown[0] == "recall" and (side != self.on_unit or self.mode is None):
            self._recall_side(side)
        try:
            return self._play(side, mode, phrase)
        except Exception:
            self.quiet()          # a scene or audio that would not start: nothing stays connected
            raise

    def _play(self, side, mode, phrase):
        port = USB_IN if mode in PHRASE_MODES else self.physical_input
        held = self.unit.read()
        if self.shown[0] != "pair":
            # One sound on its own preset, played with its own routing: a preset spread over several rows whole.
            wanted = held.with_routes(routed(self.sides[side], port, MULTI_OUT).routes)
            for r, row in enumerate(wanted.rows):
                if row.outlet not in (0, 16, 17, 18):
                    level = self._level(side, r)
                    wanted = wanted.with_row(r, replace(row, output=tuple({**dict(row.output), VOLUME: level,
                                                                           MUTE: self._own_mute(side, r)}.items())))
            self.connected = True             # from the first route set, until `quiet`
            self.unit.apply(wanted, current=held)
            self._keep_scene()
            self._loop(mode, phrase)
            self._strings(mode)
            self.active, self.mode = side, mode
            return {"side": side, "mode": mode}
        wanted = held
        for name in ("a", "b"):
            if self.sides[name] is None:
                continue
            # Each side with its own routing over its two rows (a row feeding the next stays joined); the side
            # not heard has no input and its outputs muted.
            first = self._first_row(name)
            on = name == side
            routes = routed(self.sides[name], port if on else 0, MULTI_OUT).routes
            for offset in (0, 1):
                inlet, outlet = routes[offset] if offset < len(routes) else (0, 0)
                if not on and inlet not in INTERNAL:
                    inlet = 0
                row = wanted.rows[first + offset]
                output = dict(row.output)
                if outlet not in INTERNAL:
                    level = self._level(name, offset)
                    output.update({VOLUME: level, MUTE: self._own_mute(name, offset) if on else 1.})
                wanted = wanted.with_row(first + offset, replace(row, inlet=inlet, outlet=outlet,
                                                                 output=tuple(output.items())))
        self.connected = True
        self.unit.apply(wanted, current=held)
        self._keep_scene()
        self._loop(mode, phrase)
        self._strings(mode)
        self.active, self.mode = side, mode
        return {"side": side, "mode": mode}

    def _inputs(self):
        """The USB channels of the guitar, (dry, wet left, wet right): they depend on the unit's USB Dry/Wet
        setting, read once."""
        if self.dry_channel is None:
            from lab.qc.device import recording_channels

            self.dry_channel = tuple(recording_channels(self.unit.device, self.physical_input))
        return self.dry_channel

    def _dry(self):
        return self._inputs()[0]

    def _strings(self, mode):
        """Watch the dry guitar while the guitar plays and that was asked for; otherwise free the driver. A watch
        that cannot open (another program holds the driver) leaves the guitar playing, unwatched."""
        if mode != "guitar" or not self.watch_strings:
            self.audio.release()
        elif self.audio.watching is None:
            try:
                self.audio.strings(self._inputs())
            except Exception:  # noqa: BLE001  the guitar plays on; `watch` says nothing of the strings
                self.audio.release()

    def _loop(self, mode, phrase):
        """Keep the phrase going while switching sides, round and round ("phrase") or once through ("once"); start
        it again when the phrase itself or the way it plays changed, or when a pass played once is over."""
        import numpy as np

        once = mode == "once"
        if mode in PHRASE_MODES and phrase is not None:
            same = (self.loop is not None and self.loop_phrase is not None and self.loop_phrase.shape == phrase.shape
                    and np.array_equal(self.loop_phrase, phrase) and self.loop.once == once and not self.loop.over)
            if not same:
                from lab.hearing.audio import Loop

                if self.loop is not None:
                    self.loop.stop()
                self.loop = self.loop_phrase = None       # nothing cached if the new one fails to start
                self.loop = Loop(self.audio, phrase, once=once).start()
                self.loop_phrase = phrase
        if mode not in PHRASE_MODES and self.loop is not None:
            self.loop.stop()
            self.loop = self.loop_phrase = None

    def _on_ours(self):
        """Whether the unit is still on the slot the app made ready (the player may have chosen another)."""
        return self.unit.slot is not None and same_slot(self.unit.position(), self.unit.slot)

    def watch(self):
        """While something plays: if the player chose another preset on the unit, stop sending audio at once and
        leave that preset alone. Returns {"moved": True} when that happened, and with it "quiet_for": the seconds
        since a note was last played on the dry guitar, while it is watched (else None)."""
        watching = self.audio.watching if self.mode == "guitar" else None
        quiet_for = watching.quiet_for() if watching is not None else None
        if self.mode is None or self._on_ours():
            return {"moved": False, "quiet_for": quiet_for}
        if self.loop is not None:
            self.loop.stop()
            self.loop = self.loop_phrase = None
        self.audio.release()
        self.mode, self.shown = None, None
        return {"moved": True, "quiet_for": None}

    def _recall_side(self, side):
        chain = self.sides[side]
        self.on_unit = None
        slot, held = self.rig.ready(chain)
        self.knobs[side] = {}
        self.shown = ("recall", slot, held)
        self.on_unit = side
        if self.wanted[side] is not None and self.wanted[side][0]:
            self.turn(side, *self.wanted[side])   # turned while the other side was on the unit

    def scene(self, scene):
        """Choose the scene heard (0 to 7). It is kept when A and B are made ready again or recalled."""
        self.chosen_scene = scene
        if self.shown is not None and self._on_ours():
            self.unit.select_scene(scene)
        return scene

    def _keep_scene(self):
        chosen = self.chosen_scene
        if chosen is not None and self.unit.scene() != chosen:
            self.unit.select_scene(chosen)

    def quiet(self):
        """Disconnect every input, keeping the place in the phrase."""
        self.audio.release()
        if self.loop is not None:
            self.loop.stop()
            self.loop = self.loop_phrase = None
        if (self.mode is not None or self.connected) and self._on_ours() and self.slots.ours(self.unit.slot):
            held = self.unit.read()
            if any(row.inlet not in INTERNAL for row in held.rows):
                self.unit.apply(held.with_routes([(0 if row.inlet not in INTERNAL else row.inlet, row.outlet)
                                                  for row in held.rows]))
        self.mode, self.connected = None, False

    # ---- shaping ----

    def turn(self, side, values, scene=None):
        """Set one side's Shape knobs. Returns the edits made, in display units, for the desk to show."""
        from lab.sound import knobs

        # The knobs work on the side as the unit holds it, where every value is stated.
        chain = self.bases[side]
        if chain is None:
            return []
        self.wanted[side] = (dict(values), scene)
        if self.shown is None or (self.shown[0] != "pair" and (self.on_unit != side or not self._on_ours())):
            # That side's preset is not the one on the unit: the knobs go on when it is recalled.
            return knobs.moves(chain, values)
        targets = knobs.targets(chain, values, scene=scene)
        first = self._first_row(side) if self.shown and self.shown[0] == "pair" else 0
        wanted = {}
        for (row, column, index), value in targets.items():
            wanted[(row + first, column, index)] = value
        # Values a knob moved earlier and no longer moves go back to the sound's own.
        for key in self.knobs[side]:
            if key not in wanted:
                row, column, index = key
                block = chain.block(row - first, column)
                if index is None:
                    wanted[key] = block.bypass
                else:
                    wanted[key] = block.values.get(index)
        held = self.unit.read()
        changed = held
        for (row, column, index), value in wanted.items():
            block = changed.block(row, column)
            if block is None:
                continue
            block = replace(block, bypass=value) if index is None else block.set(index, value)
            changed = changed.with_block(row, column, block)
        # A scene-assigned knob writes several scenes. Keep the one actually playing on the unit.
        self.unit.apply(changed, current=held, preserve_scene=True)
        self.knobs[side] = {key: value for key, value in wanted.items() if key in {
            (row + first, column, index) for (row, column, index) in targets}}
        return knobs.moves(chain, values)

    def level(self, side, db, *, peak_limit=None):
        """Set the level a side is played at. `listening`, when set, maps what is asked to what is played (the
        Levels window's listening level); the result stays within the floor and the ceiling."""
        before = self.levels[side]
        self._set_level(side, db, peak_limit)
        if self.mode is not None and side == self.active and abs(self.levels[side] - before) > .05:
            self.play(side, self.mode)

    def _set_level(self, side, db, peak_limit):
        self.asked[side] = db
        self.peak_limits[side] = peak_limit
        played = self.listening(db) if self.listening else db
        base = self.bases.get(side)
        owns = [self._own_db(side, r) for r, row in enumerate(base.rows) if row.outlet not in INTERNAL] if base else []
        loudest = max((db for own in owns for db in (own if isinstance(own, tuple) else (own,))), default=0.)
        ceiling = CEILING_DB - round(loudest, 4)
        if peak_limit is not None:
            ceiling = min(ceiling, peak_limit)
        self.levels[side] = max(-40., min(ceiling, played))

    def listen_at(self, listening):
        """Play every side through `listening` (asked dB -> played dB) from now on, or as asked when None."""
        self.listening = listening
        for side in ("a", "b"):
            self.level(side, self.asked.get(side, PREVIEW_DB), peak_limit=self.peak_limits.get(side))
        return dict(self.levels)

    # ---- listening, reading, saving ----

    def measure_round_trip(self, *, stop=None):
        check_replay(self.unit, stop)
        self.quiet()
        self.shown = None
        self.connected = True
        try:
            self.offset = calibrate(self.rig, self.audio, self.slots.folder, stop=stop)
        finally:
            self.quiet()
        return self.offset

    def hear(self, chain, dry, scene=0, *, stop=None, interrupt=False):
        """What `chain` does to the phrase in `scene`, measured silently. Whatever was playing stops. With
        `interrupt` (the guitar was live), a note played on the dry guitar during a replay ends it (`Played`)."""
        return self._hear(chain, dry, scene, stop=stop, interrupt=interrupt)

    def hear_shaped(self, chain, knobs, dry, scene=0, *, stop=None, interrupt=False):
        """Listen with Shape applied to the unit's actual values, retaining the sound's own routes."""
        return self._hear(chain, dry, scene, stop=stop, interrupt=interrupt, knobs=knobs)

    def _hear(self, chain, dry, scene, *, stop, interrupt, knobs=None):
        check_replay(self.unit, stop)
        channel = self._dry() if interrupt else None
        self.quiet()
        self.shown = None               # the unit is borrowed: A and B must be made ready again, also after a failure
        if self.offset is None:
            self.measure_round_trip(stop=stop)
        self.audio.interrupt = channel
        try:
            self.connected = True
            try:
                return listen(self.rig, self.audio, chain, dry, self.offset, stop=stop, scene=scene, knobs=knobs)
            except RoundTripChanged:
                self.measure_round_trip(stop=stop)
                self.connected = True
                return listen(self.rig, self.audio, chain, dry, self.offset, stop=stop, scene=scene, knobs=knobs)
        except Exception:
            self.quiet()
            raise
        finally:
            self.audio.interrupt = None

    def read(self, slot):
        """The chain and name of a preset saved on the unit."""
        self.quiet()
        self.slots.may_leave()
        self.shown = None
        self.unit.slot = None
        held = self.unit.recall(slot)
        self.visited = slot                 # the app moved the unit here, so it may move it back on close
        if self.unit.firmware == native.FIRMWARE:
            native.keep(self.slots.folder, self.unit.recalled_preset)
        versions.remember(self.slots.folder, self.unit, slot, "read")
        return held, self.unit.recalled_name

    def save_slots(self, rows, group, contiguous, journal_folder, verify_recall=True, *, stop=None):
        from lab.qc.set_save import checked_plan

        return checked_plan(self, rows, group, contiguous, journal_folder, verify_recall, stop=stop)

    def save(self, chain, name, knobs=None, *, operation=None, previous=None, journal_folder=None, stop=None):
        """Write a sound to the next free slot of the Tone Lab setlist, ready to play with the guitar.

        `knobs` are the sound's Shape knob positions. They are applied to the chain as the unit holds it once
        built, where every value is stated: a design leaves most values to the unit, and a knob can only move
        a value that is there."""
        from lab.qc import set_save
        from lab.qc.unit import Mismatch, Stopped

        if operation:
            set_save.check_selection(self.unit, previous)
            if operation.get("input") != self.physical_input:
                raise Moved("The guitar input changed. Check the set again.")
            if (operation["name"] != name or operation["chain"] != chain.slot_key()
                    or operation["knobs"] != (knobs or {})):
                raise Moved("The chosen sound changed. Check the set again.")
        self.quiet()
        here = self._presenting() and self.present_chain == chain
        self.shown = None
        target = operation["slot"] if operation else self.slots.free_for_saving()
        # Its own routing, from the guitar input to the unit's outputs: a preset spread over several rows whole.
        # Every row's own level and mute are kept as the sound has them.
        playable = chain.with_routes(routed(chain, self.physical_input, MULTI_OUT).routes)
        if not operation:
            self.slots.claim_save(target)
        # A stored silent preset already holds every model and its actual defaults.
        # On a miss build just once, without an intermediate write to the cache.
        if here and self.slots.scratch(self.unit.slot):
            self.unit.guard()
            self.unit.apply(self.bases[self.on_unit], stop=stop)
        elif self.slots.cached(chain.slot_key()) is not None:
            self.rig.ready(chain, stop=stop, expected=previous)
        else:
            self.rig.build(chain, store=False, stop=stop, directory_checked=not operation, expected=previous)
        if knobs:
            from lab.sound.knobs import apply as with_knobs

            held = self.unit.read()
            playable = with_knobs(held.with_routes(playable.routes), knobs)
        # Preparation can take a while. Check the destination again before connecting a playable input.
        self.slots.refresh()
        self.slots.claim_save(target)
        self.unit.guard()
        if self.unit.scene() != 0:
            self.unit.select_scene(0)
        self.connected = True
        expected = None

        def before_write(preset):
            nonlocal expected
            self.slots.claim_save(target)
            if operation:
                expected = set_save.expect(journal_folder, operation, preset, self.unit.firmware)
                self.slots.note_visit(target)
            if stop is not None and stop.is_set():
                raise Stopped("Save stopped.")

        try:
            self.unit.apply(playable, stop=stop)          # connected as it will be played, and stored so
            stored = self.unit.store(target, name, before_write=before_write)
            if operation and set_save.content(self.unit.recalled_preset, self.unit.firmware) != expected:
                raise Mismatch("The saved preset's complete contents did not match what was prepared.")
        except Exception as error:
            # A set retry needs the reopened preset clean. A live scratch preset can still be disconnected.
            written = False
            try:
                written = same_slot(self.unit.position(), target)
                if written and operation:
                    self.connected = False      # leave the reopened preset clean for recovery
                elif written:
                    self.unit.slot = target
            except Exception:  # noqa: BLE001
                pass
            self.quiet()
            if written:
                raise RuntimeError(f"Tone Lab {target['position'] + 1} may hold {name!r} now, but saving it could "
                                   f"not be confirmed: {error}") from error
            raise
        # Saved as it will be played, from the guitar input. Left as saved: disconnecting it now would be an edit to
        # the preset just written. The desk makes A and B ready again at once.
        self.connected = False
        versions.remember(self.slots.folder, self.unit, target, "save")
        if operation:
            return target, stored, expected
        return target, stored

    def inputs(self, physical_input=None):
        """Which USB channels carry the dry guitar and the processed sound now, and what the unit is on: for the
        Guitar Learner, which records the inputs itself and cannot open the unit while the engine holds it.
        Returns {"channels": (dry, wet left, wet right), "preset", "scene", "position", "firmware", "ours"};
        "ours" says whether the unit is on a slot the app works in or put up itself, and not on a preset the
        player chose by hand."""
        from lab.qc.device import recording_channels

        channels = recording_channels(self.unit.device, physical_input or self.physical_input)
        position = self.unit.position()
        ours = self.slots.scratch(position) or same_slot(position, self.unit.slot)
        return {"channels": tuple(channels), "preset": self.unit.name(), "scene": self.unit.scene(),
                "position": position, "firmware": self.unit.firmware, "ours": bool(ours)}

    def record(self, seconds, side=None, knobs=None, *, stop=None, progress=None, enough=None):
        """Record the guitar for `seconds` at most, or until `enough` is set: its dry input, as it reaches the unit
        before any processing, and the processed stereo return. With `side`, the player hears (and the wet take
        holds) that side's sound while playing. Returns the audio as (dry, wet left, wet right) columns.
        `progress("open")` says when the input is open."""
        from lab.qc.device import recording_channels

        started = (lambda: progress("open")) if progress else None
        watching = self.audio.watching
        if (watching is not None and self.mode == "guitar" and side == self.active
                and tuple(watching.channels) == tuple(self._inputs())):
            # The guitar already plays through this side and its inputs are open: the take is cut from them,
            # starting a moment before it was asked for, so that nothing is lost to opening the input.
            return watching.take(seconds, cancel=stop, enough=enough, started=started)
        self.quiet()
        # Which USB channels carry the dry input depends on the unit's USB Dry/Wet setting: read before anything
        # is connected.
        channels = list(recording_channels(self.unit.device, self.physical_input))
        try:
            if side is not None and self.sides.get(side) is not None:
                self.play(side, "guitar")
                if knobs:
                    self.turn(side, knobs)       # the wet take is the sound as shaped, as it is named
            return self.audio.record(seconds, channels, cancel=stop, enough=enough, started=started)
        finally:
            self.quiet()
