"""The Quad Cortex, real or simulated, behind one guarded interface.

Every rule about writing to the unit lives here, once:

- Nothing is written unless the selected preset is the one being worked on.
  It is checked before every write: a player who selects another preset on
  the unit between two writes must not have the next one land on theirs.
  Asking the unit costs about 0.1 s a write; that is the price.
- A chain is put on the unit by `apply`, which plans the writes (see
  `chain.py`), carries them out in order, then reads back until the unit
  holds what was asked for. Where the old code paused for a fixed time after
  each write, this reads back until the change is there, with a limit.
- A row's output volume never goes above `CEILING_DB`.
- A block the unit leaves out was refused for want of processing, and
  `Refused` names it.
- `stop` is honoured between any two writes.
- The unit may show a change a moment after it was written, and may leave a
  read unanswered. Every check after a write reads until the change shows,
  within `SETTLE` seconds; a read that goes unanswered inside such a wait is
  "not shown yet", and outside one it is asked once more.
- When a change fails after an input was being connected, the input is taken
  off by writing so, without first asking the unit what it holds: what it
  shows may be older than what it does.

The device library re-queues retained packets each time a reply matches, so a
polled request grows its queue without bound. `device.Device` clears it under
the library's lock around every read, `position` included.
"""

from dataclasses import replace
import time

from qc_mcp import leveling
from qc_mcp.transport import QCError

from lab.sound import catalog
from lab.sound.chain import differences, from_preset, plan_levels, plan_routes, plan_structure, plan_values, same

CEILING_DB = 6.        # a row's output volume, in dB, never goes above this
SETTLE = 3.            # seconds to wait for the unit to show a change before giving up
POLL = .05


class Moved(RuntimeError):
    """The selected preset is not the one being worked on. Nothing more was written."""


class Refused(RuntimeError):
    """The unit did not accept a block, which it does silently when its processing is full."""


class Stopped(RuntimeError):
    """The work was stopped between two writes."""


class Mismatch(RuntimeError):
    """The unit did not end up holding what was asked for."""


def bounded(chain):
    """The chain with no row's output volume above the ceiling."""
    top = leveling.norm_of(CEILING_DB)
    rows = []
    for row in chain.rows:
        output = dict(row.output)
        value = output.get(catalog.LANE_VOLUME)
        if isinstance(value, tuple):
            output[catalog.LANE_VOLUME] = tuple(min(item, top) for item in value)
        elif value is not None:
            output[catalog.LANE_VOLUME] = min(value, top)
        rows.append(replace(row, output=tuple(output.items())))
    return replace(chain, rows=tuple(rows))


def same_slot(a, b):
    return (bool(a) and bool(b) and a.get("folder_key") == b.get("folder_key")
            and int(a.get("position", -1)) == int(b.get("position", -2)))


class Unit:
    def __init__(self, device, *, pace=.0, settle=SETTLE, clock=time.monotonic, sleep=time.sleep):
        self.device = device
        self.pace = pace          # seconds between two writes; the real unit has not needed more than this
        self.settle = settle
        self.clock, self.sleep = clock, sleep
        self.slot = None          # the slot being worked on; writes are refused anywhere else
        self.firmware = getattr(device, "firmware", None)
        self.recalled_preset = None

    # ---- reading ----

    def position(self):
        return self.device.get_setlist_position()

    def _preset(self):
        """Read name and grid in the same reply."""
        try:
            preset = self.device.get_current_preset()
        except QCError:
            return None
        return preset

    def _held(self):
        preset = self._preset()
        return None if preset is None else from_preset(preset)

    def read(self):
        """What the unit holds. A read it leaves unanswered is asked once more."""
        for _ in range(2):
            held = self._held()
            if held is not None:
                return held
        raise RuntimeError("The Quad Cortex did not return its preset.")

    def shows(self, test, what):
        """Read the preset until `test(held)` is true and return it. A read left unanswered is not shown yet."""
        def shown():
            held = self._held()
            return held if held is not None and test(held) else None
        return self.until(shown, what)

    def name(self):
        return self.device.get_current_preset().name

    def scene(self):
        state = self.device.read_state("Scene")
        if state is None:
            raise RuntimeError("The Quad Cortex did not say which scene is selected.")
        return int(state.selected_scene)

    def dirty(self):
        """Whether the selected preset has unsaved edits: True, False, or None when the unit did not say (asked
        twice). Callers treat None as edits that must not be lost."""
        for _ in range(2):
            try:
                state = self.device.read_state("PresetDirty")
            except QCError:
                state = None
            if state is not None:
                return bool(getattr(state, "is_dirty", getattr(state, "dirty", False)))
        return None

    def until(self, test, what):
        """Read until `test()` is true. Raise when the unit has not shown it within `settle` seconds."""
        deadline = self.clock() + self.settle
        while True:
            result = test()
            if result:
                return result
            if self.clock() > deadline:
                raise Mismatch(f"The Quad Cortex did not show {what}.")
            self.sleep(POLL)

    # ---- moving between presets ----

    def guard(self, expected=None):
        expected = self.slot if expected is None else expected
        if expected is not None and not same_slot(self.position(), expected):
            raise Moved("The selected preset changed on the Quad Cortex. Nothing more was written to it.")

    @property
    def recalled_name(self):
        return self.recalled_preset.name if self.recalled_preset is not None else None

    def recall(self, slot):
        self.device.recall(folder_key=slot["folder_key"], position=slot["position"],
                           is_factory=slot.get("is_factory", False))
        self.until(lambda: same_slot(self.position(), slot), "the recalled preset")
        # The slot number can arrive before the new grid. Confirm two consecutive views,
        # including the name, without a second independent name lookup.
        previous = self._preset()

        def settled():
            nonlocal previous
            here = self._preset()
            if here != previous:
                previous = here
                return None
            return here

        confirmed = self.until(settled, "the recalled preset contents")
        if not same_slot(self.position(), slot):
            raise Moved("The selected preset changed during recall.")
        self.recalled_preset = confirmed
        return from_preset(confirmed)

    def select_scene(self, scene):
        self.guard()
        self.device.set_scene(scene)
        self.until(lambda: self.scene() == scene, f"scene {'ABCDEFGH'[scene]}")

    def load_grid(self, slots, key, wanted, *, stop=None):
        """Try one silent working-preset update in the existing build slot.

        None means the ordinary builder should run. Once the update is sent
        an uncertain result stops the job before any input or save.
        """
        from lab.qc import assemble, native, trace
        from lab.qc.slots import BUILD, BUILD_NAME

        def ordinary(reason):
            path = "native unavailable" if wanted.native_only else "ordinary"
            trace.event(self.device, "build", path=path, reasons=[reason])
            return None

        if not same_slot(self.slot, BUILD):
            raise Moved("The Tone Lab build slot is no longer selected.")
        build_name = slots.held(BUILD)
        if not build_name:
            return ordinary("build slot has no template")
        if build_name != BUILD_NAME or self.recalled_name != BUILD_NAME:
            raise Moved("The preset in the Tone Lab build slot changed.")
        if self.firmware != native.FIRMWARE:
            return ordinary("working-grid update unavailable on this firmware")
        base = self.recalled_preset
        source = native.read(slots.folder, key)
        reasons = []
        if source is not None:
            target = native.on_build(source, base, wanted)
            if target is None:
                return ordinary("native grid does not match the disconnected build")
            path = "native"
        elif not wanted.native_only and assemble.eligible(base, wanted):
            target = assemble.generate(slots.folder, base, wanted, decline=reasons.append)
            path = "generated"
        else:
            return ordinary("original grid unavailable" if wanted.native_only else "unsupported sound or build grid")
        if self._preset() != base:
            raise Moved("Could not confirm the Tone Lab build slot.")
        current = from_preset(base)
        silent = current.with_routes([(0, row.outlet) for row in current.rows])
        if current != silent:
            self.run(plan_routes(current, silent), stop)
            self.guard()
            self.shows(lambda held: held == silent, "the disconnected build slot")
        if target is None:
            current, placed = self._new_layout(silent, wanted, stop)
            assemble.learn(slots.folder, placed)
            # A few isolated edits cost less than a complete transfer.
            writes = plan_values(current, wanted) + plan_levels(current, wanted) + plan_routes(current, wanted)
            if len(writes) >= 5:
                target = assemble.generate(slots.folder, placed, wanted, placed=True, decline=reasons.append)
            else:
                reasons.append("incremental edits cost less after placement")
            if target is None:
                result = self.apply(wanted, current=current, stop=stop)
                trace.event(self.device, "build", path="ordinary after placement", reasons=reasons)
                return result
            path = "generated after placement"
        result = self._replace_grid(target, stop)
        trace.event(self.device, "build", path=path, reasons=reasons)
        return result

    def _new_layout(self, silent, wanted, stop):
        """Let the unit place unfamiliar rows. Confirm a clear grid before learning any defaults."""
        from lab.qc.slots import BUILD_NAME

        operations = plan_structure(silent, wanted, fresh=True)
        self.run((op for op in operations if op.kind != "add"), stop)
        self.guard()
        self.shows(lambda held: not held.blocks and not any(row.inlet for row in held.rows),
                   "the empty build slot")
        self.run((op for op in operations if op.kind == "add"), stop)
        current, placed = self._placed(wanted)
        self.guard()
        if placed.name != BUILD_NAME or any(row.inlet for row in current.rows):
            raise Moved("The disconnected build slot changed during assembly.")
        return current, placed

    def _replace_grid(self, target, stop):
        """Commit a silent update to the working grid and verify it before any routing or save."""
        self.guard()
        if stop is not None and stop.is_set():
            raise Stopped("Stopped.")
        self.device.update_working_preset(target)
        # CorOS clears the working name. Require every other field to survive
        # in a separate, request-matched read, including the absence of old blocks.
        target.name = ""

        def confirmed():
            self.guard()
            return self._preset() == target

        self.until(confirmed, "the complete preset update")
        self.guard()
        if stop is not None and stop.is_set():
            raise Stopped("Stopped.")
        # A design leaves most controls unspecified. Keep the actual defaults for Shape and saving.
        return from_preset(target)

    def store(self, slot, name, *, before_write=None):
        """Save the working preset into a slot under a name, and confirm it by recalling it."""
        if not name.strip() or len(name) > 24 or any(c in name for c in '\\/:*?"<>|\r\n'):
            raise ValueError("A preset name is up to 24 characters without file path punctuation.")
        self.guard()
        if before_write is None:
            built = self.read()
        else:
            preset = self._preset()
            if preset is None:
                raise Mismatch("The playable preset could not be read before saving.")
            built = from_preset(preset)
            before_write(preset)
            self.guard()
            if self._preset() != preset:
                raise Moved("The playable preset changed before the file command.")
        self.guard()
        self.device.write_preset_file(slot["folder_key"], slot["position"], name)
        self.until(lambda: same_slot(self.position(), slot), "the saved preset selected")
        stored = self.recall(slot)
        if self.recalled_name != name:
            raise Mismatch("The saved preset came back under a different name.")
        wrong = differences(stored, built)
        if built.source_grid != stored.source_grid:
            wrong.append("the native grid changed")
        if wrong:
            raise Mismatch("The saved preset did not match what was built: " + "; ".join(wrong[:3]))
        self.slot = slot
        return stored

    # ---- writing ----

    def execute(self, op):
        kind, args = op.kind, op.args
        device = self.device
        if kind == "route":
            device.set_routing(args[0], in_portid=args[1], out_portid=args[2])
        elif kind == "delete":
            device.delete_block(*args)
        elif kind == "add":
            row, column, model_id = args
            device.add_block(model_id, row=row, column=column)
        elif kind == "split":
            device.set_split_points(*args)
        elif kind == "param":
            row, column, index, value = args
            if isinstance(value, str):
                device.set_param_typed(row, column, index, [[None, None, value]])
            else:
                device.set_param(row, column, index, value)
        elif kind == "assign":
            device.assign_param_to_scenes(*args)
        elif kind == "expression":
            device.assign_expression(*args)
        elif kind == "stomp":
            device.assign_stomp(*args, settle_s=0)
        elif kind == "unstomp":
            device.unassign_stomp(*args, settle_s=0)
        elif kind == "momentary":
            device.set_stomp_momentary(*args)
        elif kind == "bypass":
            row, column, flag = args
            device.set_block_bypass(row, column, bool(flag))
        elif kind == "lane":
            row, field, index, value = args
            if field == "output_control" and index == catalog.LANE_VOLUME:
                value = min(value, leveling.norm_of(CEILING_DB))
            device.set_lane_param(row, field, index, value)
        elif kind == "lane_assign":
            device.assign_lane_to_scenes(*args)
        elif kind == "label":
            device.set_scene_label(*args)
        elif kind == "scene":
            self.select_scene(args[0])
        else:
            raise ValueError(f"Unknown write {kind}.")
        if self.pace:
            self.sleep(self.pace)

    def run(self, ops, stop=None):
        """Carry out writes, checking the selected preset before each one."""
        for op in ops:
            if stop is not None and stop.is_set():
                raise Stopped("Stopped.")
            self.guard()
            self.execute(op)

    def _placed(self, wanted):
        """The confirmed chain and its full device data, as soon as every model is in place."""
        def layout(chain):
            return [(row, column, block.model) for row, column, block in chain.blocks]

        expected = layout(wanted)

        def placed():
            preset = self._preset()
            if preset is None:
                return None
            held = from_preset(preset)
            return (held, preset) if layout(held) == expected else None

        try:
            return self.until(placed, "every block in place")
        except Mismatch:
            self.guard()  # A block missing from another preset was not refused: the player moved.
            held = self.read()
            missing = [b.name for r, row in enumerate(wanted.rows) for c, b in enumerate(row.cells)
                       if b is not None and (held.block(r, c) is None or held.block(r, c).model != b.model)]
            if missing:
                raise Refused(f"The Quad Cortex has no processing left for {missing[0]}. "
                              "Remove a block or choose a lighter one.") from None
            raise

    def check_scene_support(self, wanted, current=None):
        """Decline unverified scene edits before changing a grid. Existing values may stay in place."""
        for r, row in enumerate(wanted.rows):
            before = current.rows[r] if current else None
            if not row.split:
                continue
            for field in ("mixer", "splitter"):
                held = dict(getattr(before, field)) if before and before.split == row.split else {}
                for index, value in getattr(row, field):
                    old = held.get(index)
                    if old is not None and (not isinstance(value, tuple) or isinstance(old, tuple)) and same(old, value):
                        continue
                    values = value if isinstance(value, tuple) else (value,)
                    if any(isinstance(item, str) for item in values) or (
                            (isinstance(old, tuple) or isinstance(value, tuple)) and
                            not getattr(self.device, "supports_split_scene_writes", False)):
                        raise Refused(f"The {field} on row {r + 1} has values Tone Lab cannot write. "
                                      "Edit it in Cortex Control.")
        if getattr(self.device, "supports_scene_selectors", False):
            return
        for r, column, block in wanted.blocks:
            before = current.block(r, column) if current else None
            held = before.values if before and before.model == block.model else {}
            for index, value in block.params:
                old = held.get(index)
                if old != value and any(isinstance(items, tuple) and any(isinstance(item, str) for item in items)
                                        for items in (old, value)):
                    raise Refused(f"{block.name} on row {r + 1} changes a selector by scene. "
                                  "Edit it in Cortex Control.")

    def apply(self, wanted, *, stop=None, sounding=(), fresh=False, current=None, preserve_scene=False):
        """Make the unit hold `wanted`, and return what it holds afterwards.

        `sounding` are rows that may stay connected while their blocks change.
        `fresh` adds every block anew, so that values the chain leaves unset are
        the unit's own and not what the slot held before. `current` is what the
        unit holds when the caller has just read it, to save reading it again.
        `preserve_scene` keeps the selected scene when writing scene values live.
        """
        wanted = bounded(wanted)
        current = self.read() if current is None else current
        self.check_scene_support(wanted, None if fresh else current)
        structure = plan_structure(current, wanted, sounding=sounding, fresh=fresh)
        self.run(structure, stop)
        if fresh:
            current = self.read()
        if structure:
            current, _ = self._placed(wanted)
        resting_scene = None
        for attempt in range(2):
            ops = plan_values(current, wanted, resting_scene=resting_scene)
            if not ops:
                break
            if preserve_scene and resting_scene is None and any(op.kind == "scene" for op in ops):
                resting_scene = self.scene()
                ops = plan_values(current, wanted, resting_scene=resting_scene)
            self.run(ops, stop)
            try:
                # The values are waited for as the blocks are. One the unit has not shown by then is written
                # once more, and the check at the end decides.
                current = self.shows(lambda held: not plan_values(held, wanted), "the values")
            except Mismatch:
                current = self.read()
        levels = plan_levels(current, wanted)
        if any(op.kind == "scene" for op in levels):
            levels = plan_levels(current, wanted, resting_scene=self.scene())   # the player stays on their scene
        self.run(levels, stop)
        routes = plan_routes(current, wanted)
        # Every row's level must be on the unit before any input is connected: a level the unit did not take
        # would play the sound at whatever the preset holds. A mute needs no such check: one the unit did not
        # take leaves a row silent, or its input is taken off by the routes that follow and checked below.
        if routes and any(op.kind == "lane" and op.args[2] == catalog.LANE_VOLUME for op in levels):
            def unlevelled(held):
                return [r for r, want in enumerate(wanted.rows) for index, value in want.output
                        if index not in dict(held.rows[r].output) or not same(dict(held.rows[r].output)[index], value)]
            try:
                self.shows(lambda held: not unlevelled(held), "the levels")
            except Mismatch:
                row = (unlevelled(self.read()) or [0])[0]
                raise Mismatch(f"The Quad Cortex did not take the level of row {row + 1}, so nothing was "
                               "connected.") from None
        try:
            self.run(routes, stop)
            self.guard()
            try:
                held = self.shows(lambda held: not differences(held, wanted), "the chain")
            except Mismatch:
                wrong = differences(self.read(), wanted)
                raise Mismatch("The Quad Cortex did not confirm the chain: " + "; ".join(wrong[:3])) from None
        except Exception:
            self._disconnect(routes)
            raise
        return held

    def _disconnect(self, routes):
        """After a failure: take the input off every row this change was connecting, as far as the unit lets.
        Written without asking what the unit holds first: a unit that has not yet shown the connection would
        be taken to have none, and left sounding."""
        try:
            for op in routes:
                row, inlet, outlet = op.args
                self.guard()
                self.device.set_routing(row, in_portid=inlet if inlet in (16, 17, 18) else 0, out_portid=outlet)
        except Exception:  # noqa: BLE001
            pass
