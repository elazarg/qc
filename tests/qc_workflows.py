"""Repeat the QC API review on synthetic sounds. Counts are calls, never hardware timings.

Run directly to compare the observations with docs/QC_API_PLAN.md after a change.
"""

from argparse import ArgumentParser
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
from statistics import median
from time import perf_counter
from unittest.mock import patch

from lab.qc import discovery, native, sim
from lab.sound.chain import Chain, Row, from_preset, plan_values
from lab.sound.sounds import Sound
from lab.tools.levels import measure_set
from lab.tools.levels import with_trim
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


def save_set(warm, songs=3):
    device = sim.SimUnit()
    with patch.object(sim, "SimUnit", return_value=device), fixture(StudioCase()) as case:
        sets = case.studio.sets
        items = sets.current()["items"]
        targets = {}
        models = ((PLEXI, V30), (HIWATT, GREENBACK), (HIWATT, V30))
        for i in range(songs):
            pair = models[i % len(models)]
            sound = Sound(f"Song {i + 1}", one_row(*pair), {"kind": "designed"})
            if i >= len(models):
                sound.chain, _ = with_trim(sound.chain, -(i + 1) / 3)
            case.studio.store.save(sound)
            items.append({"request": sound.name, "round": None, "sound": sound.id})
            targets[i, 0] = sound.chain, {}
        if warm:
            case.host.call("lab.tools.levels.measure_set", targets, case.studio.phrase[1]).result(30)

        def save():
            began = perf_counter()
            with count_calls(device) as counts:
                sets.save_set()
                case.settle(60)
            return {**counts, "seconds": round(perf_counter() - began, 3),
                    "changed_slots": [args[1] for name, args in device.log if name == "save"],
                    "status": case.studio.state.status}

        first = save()
        repeat = save()
        receipt = items[0]["receipt"]
        slot = receipt["slot"]
        address = slot["folder_key"], slot["position"]
        original = device.slots[address]
        device.save_slot(*address, receipt["name"], [(HIWATT, {})])
        changed = save()
        changed["replacement_preserved"] = device.slots[address].chains[0].models[0].hash == HIWATT
        device.slots[address] = original
        sound = case.studio.store.sound(items[-1]["sound"])
        sound.knobs = {"drive": .3}
        case.studio.store.save(sound)
        edited = save()
        before_swap = [item.get("receipt") for item in items]
        device_before_swap = deepcopy(device.slots)
        items[-2], items[-1] = items[-1], items[-2]
        swapped = save()
        items[-2], items[-1] = items[-1], items[-2]
        for item, saved in zip(items, before_swap):
            item["receipt"] = saved
        device.slots = device_before_swap
        items[-2], items[-1] = items[-1], items[-2]
        sets.contiguous = True
        consecutive = save()
        sets.contiguous = False
        sound = case.studio.store.sound(items[-1]["sound"])
        sound.knobs = {"drive": -.3}
        case.studio.store.save(sound)
        original_writer = device.write_preset_file

        def lost_reply(folder, position, name):
            original_writer(folder, position, name)
            raise RuntimeError("Simulated loss of the save reply")

        with patch.object(device, "write_preset_file", lost_reply):
            interrupted = save()
        retried = save()
        return {"first": first, "repeat": repeat, "same_name_replacement": changed, "one_edited_song": edited,
                "swap_last_two": swapped, "consecutive_swap": consecutive, "interrupted": interrupted, "retry": retried}


def set_runs(warm, songs, trials):
    results = [save_set(warm, songs) for _ in range(trials)]
    for name, measured in results[0].items():
        times = [run[name]["seconds"] for run in results]
        measured.update(median_seconds=round(median(times), 3), slowest_seconds=max(times))
    return results[0]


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
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("Run at least one trial.")
    os.environ.pop("TONE_LAB_TRACE", None)
    with listening_worked_out_each_time():
        print(json.dumps({"sets": {f"{songs}_{'warm' if warm else 'cold'}": set_runs(warm, songs, args.trials)
                                   for songs in (3, 24) for warm in (False, True)},
                          "warm_scenes": measure_scenes(), "two_rows": listen_on_two_rows(),
                          "scene_values": scene_values(), "grid_identity": grid_identity()}, indent=2))
