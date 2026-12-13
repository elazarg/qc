"""Putting a chain on the unit so that it can be heard, without ever building it twice.

`Rig.ready(chain)` verifies a cache hit against the chain itself. On a miss the
build slot takes a matching native grid, a new design assembled from the
unit's own block defaults and processor assignments, or ordinary grid edits.
The result is checked again after it is stored in the cache.

A cached chain is stored with its inputs disconnected and its outputs as
wanted, so recalling it is silent. `Rig.connect` then sets each row's output
level and mute, and only after that connects the inputs. Nothing half-built
or at the wrong level is ever heard.
"""

from dataclasses import replace

from qc_mcp import leveling

from lab.qc import native
from lab.sound import catalog
from lab.sound.chain import differences
from lab.qc.slots import BUILD, BUILD_NAME, cache_name
from lab.qc.unit import Mismatch, Refused, Stopped

USB = (12, 14)   # the phrase from the computer in, the processed sound back to the computer


UNITY = (leveling.norm_of(0.), 0.)   # a row's output control at 0 dB, not muted


def held_silent(chain):
    """The chain with every input disconnected, every output kept, and each row's level stated.

    A row's output control that the chain leaves unset is set to 0 dB and not
    muted. Left unset it would keep whatever the build slot last held, which
    can be a mute or a trim left by something else.
    """
    rows = tuple(replace(row, inlet=0, output=tuple({catalog.LANE_VOLUME: UNITY[0], catalog.LANE_MUTE: UNITY[1],
                                                     **dict(row.output)}.items()))
                 for row in chain.rows)
    return replace(chain, rows=rows)


class Rig:
    def __init__(self, unit, slots):
        self.unit, self.slots = unit, slots
        self.recalled = False

    def ready(self, chain, *, stop=None, background=False, expected=None):
        """A slot holding `chain`, recalled from the cache or built once. Returns (slot, what it holds)."""
        self.recalled = False
        digest = chain.slot_key()
        slot = self.slots.cached(digest)
        if slot is not None:
            self.slots.may_leave()
            if background or expected is not None:
                self.unit.guard(expected)
            self.unit.slot = None
            held = self.unit.recall(slot)
            if (self.unit.recalled_name == cache_name(digest) and self.slots.verified_grid(digest)
                    and not differences(held, held_silent(chain))):
                self.recalled = True
                self.unit.slot = slot
                self.slots.touch(digest)
                return slot, held
            self.slots.forget(digest)  # Someone changed that slot. Build it again.
            if expected is not None:
                expected = slot
        return self.build(chain, stop=stop, background=background, expected=expected)

    def build(self, chain, *, stop=None, store=True, background=False, directory_checked=False, expected=None):
        """Assemble `chain` on the build slot and store it in the cache. Without `store` it stays on the build slot,
        to be played at once (and stored later, `Engine.keep`). Returns (slot, what it holds)."""
        self.unit.check_scene_support(chain)
        if not directory_checked:
            self.slots.refresh()            # the player may have saved a preset into the build slot since
        self.slots.may_leave(directory_checked=True)
        digest = chain.slot_key()
        self.slots.claim(BUILD, BUILD_NAME)
        if chain.native_only and (self.unit.firmware != native.FIRMWARE or not self.slots.held(BUILD)
                                  or native.read(self.slots.folder, digest) is None):
            raise Refused("This sound needs the original grid. Reopen the preset in Cortex Control.")
        if stop is not None and stop.is_set():
            raise Stopped("Stopped.")
        if background or expected is not None:
            self.unit.guard(expected)
        self.unit.slot = None
        self.unit.recall(BUILD)
        self.unit.slot = BUILD
        wanted = held_silent(chain)
        held = self.unit.load_grid(self.slots, digest, wanted, stop=stop)
        if held is None:
            if chain.native_only:
                raise Refused("The original grid could not be loaded intact. Open it in Cortex Control.")
            held = self.unit.apply(wanted, stop=stop, fresh=True)
        if not store:
            return BUILD, held
        # The directory read at the start may be old: the player may have saved something into the cache's slots.
        self.slots.refresh()
        target = self.slots.place_for(digest)
        self.slots.claim(target, cache_name(digest))
        if stop is not None and stop.is_set():
            raise Stopped("Stopped.")
        held = self.unit.store(target, cache_name(digest))
        wrong = differences(held, wanted)
        if wrong:
            raise Mismatch("The stored chain did not match what was asked for: " + "; ".join(wrong[:3]))
        self.slots.remember(digest, target)
        return target, held

    def connect(self, chain, routes, *, output=None):
        """Route the chain on the unit as `routes` says, with each row's output control set first.

        `output` is {row: ((index, value), ...)} for the output controls; rows
        not named keep theirs.
        """
        wanted = chain.with_routes(routes)
        if output:
            wanted = replace(wanted, rows=tuple(replace(row, output=tuple({**dict(row.output),
                                                                            **dict(output.get(r, ()))}.items()))
                                                for r, row in enumerate(wanted.rows)))
        return self.unit.apply(wanted)
