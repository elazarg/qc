"""Repeat the QC API review on synthetic sounds. Counts are calls, never hardware timings.

Run directly to compare the observations with docs/QC_API_PLAN.md after a change.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import isolated  # noqa: E402,F401
import hidden_tk  # noqa: E402,F401
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import replace
import json
import os
from unittest.mock import patch

from lab.qc import discovery, native, sim
from lab.sound.chain import Chain, Row, from_preset, plan_values
from lab.sound.sounds import Sound
from lab.tools.levels import measure_set
from support import (GREENBACK, HIWATT, PLEXI, V30, EngineCase, StudioCase, listening_worked_out_each_time,
                     note, one_row)
from test_lab_native import NativeGridTest


@contextmanager
def fixture(case):
    try:
        case.setUp()
        if isinstance(case, EngineCase):
            case.addCleanup(case.engine.close)
            case.engine.offset = case.engine.audio.LATENCY
        yield case
    finally:
        case.doCleanups()


@contextmanager
def count_calls(device):
    counts = {}
    device.log.clear()
    with patch.object(device, "list_directory", wraps=device.list_directory) as listing:
        yield counts
        counts["directory"] = listing.call_count
    for name in ("recall", "save", "add"):
        counts[name] = sum(op == name for op, _ in device.log)


def save_set(warm):
    device = sim.SimUnit()
    with patch.object(sim, "SimUnit", return_value=device), fixture(StudioCase()) as case:
        sets = case.studio.sets
        items = sets.current()["items"]
        targets = {}
        for i, pair in enumerate(((PLEXI, V30), (HIWATT, GREENBACK), (HIWATT, V30))):
            sound = Sound(f"Song {i + 1}", one_row(*pair), {"kind": "designed"})
            case.studio.store.save(sound)
            items.append({"request": sound.name, "round": None, "sound": sound.id})
            targets[i, 0] = sound.chain, {}
        if warm:
            case.host.call("lab.tools.levels.measure_set", targets, case.studio.phrase[1]).result(30)

        def save():
            with count_calls(device) as counts:
                sets.save_set()
                case.settle(30)
            return {**counts, "status": case.studio.state.status}

        first = save()
        if warm:
            items[1], items[2] = items[2], items[1]
            return {"first": first, "swap_last_two": save()}
        repeat = save()
        receipt = items[0]["receipt"]
        slot = receipt["slot"]
        device.save_slot(slot["folder_key"], slot["position"], receipt["name"], [(HIWATT, {})])
        changed = save()
        current = items[0]["receipt"]["slot"]
        held = device.slots[current["folder_key"], current["position"]]
        changed["first_amp_matches"] = held.chains[0].models[0].hash == targets[0, 0][0].block(0, 0).model
        return {"first": first, "repeat": repeat, "same_name_replacement": changed}


def measure_scenes():
    with fixture(EngineCase()) as case:
        base = one_row(PLEXI, V30)
        chain = base.with_block(0, 0, base.block(0, 0).set(0, tuple(i / 10 for i in range(1, 9))))
        targets = {(0, scene): (chain, {}) for scene in range(chain.scenes_in_use())}
        case.engine.rig.ready(chain)
        audio = case.engine.audio
        with count_calls(case.device) as counts, patch.object(audio, "reamp", wraps=audio.reamp) as replay:
            readings = measure_set(case.engine, targets, note(1, .05))
        return {**counts, "replays": replay.call_count, "readings": len(readings)}


def listen_on_two_rows():
    with fixture(EngineCase()) as case:
        row = one_row(PLEXI, V30).rows[0]
        chain = Chain((row, Row(), row))
        dry = note(1, .05)
        plain = case.engine.hear(chain, dry)
        routes = case.unit.read().routes
        with count_calls(case.device) as counts:
            neutral = case.engine.hear_shaped(chain, {}, dry)
        return {"plain": routes, "neutral": case.unit.read().routes, "neutral_calls": counts,
                "level_change_db": round(neutral.level_db - plain.level_db, 3)}


def scene_values():
    base = one_row(PLEXI, V30)
    cab = base.block(0, 1).set(1, ("CIR_aa", "CIR_bb") + ("CIR_aa",) * 6)
    split = replace(base.rows[0], split=(0, 3), mixer={0: .4})
    changed = replace(split, mixer={0: (.4, .55) + (.4,) * 6})
    ops = plan_values(Chain((split,)), Chain((changed,)))
    return {"scenes_for_two_ir_keys": base.with_block(0, 1, cab).scenes_in_use(),
            "tuple_writes_to_scalar_lane": sum(op.kind == "lane" and isinstance(op.args[-1], tuple) for op in ops)}


def grid_identity():
    with fixture(NativeGridTest()) as case:
        first = case.preset
        lane = first.chains[0]
        lane.split_control_points[0].split = 0
        lane.split_control_points[0].mix = 4
        lane.combined_splitter.add().params.add().param_values.add().float_value = .4
        second = deepcopy(first)
        second.chains[0].combined_splitter[0].params[0].param_values[0].float_value = .55
        a, b = from_preset(first), from_preset(second)
        with patch.object(case.device, "get_current_preset", side_effect=[first, second]):
            revisions = [discovery.snapshot(case.device).record()["revision"] for _ in range(2)]
        kept = [native.keep(case.folder, grid) for grid in (first, second)]
        found = native.read(case.folder, b.slot_key())
        return {"same_key": a.slot_key() == b.slot_key(), "same_revision": revisions[0] == revisions[1],
                "kept": kept, "second_key_returns_first": found is not None and found.chains == first.chains}


if __name__ == "__main__":
    os.environ.pop("TONE_LAB_TRACE", None)
    with listening_worked_out_each_time():
        print(json.dumps({"cold_set": save_set(False), "warm_set": save_set(True), "warm_scenes": measure_scenes(),
                          "two_rows": listen_on_two_rows(), "scene_values": scene_values(),
                          "grid_identity": grid_identity()}, indent=2))
