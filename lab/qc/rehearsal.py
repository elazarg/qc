"""Read the setup used for a set and check dependencies without recalling a preset."""

import json
from pathlib import Path

from lab.qc import assets, discovery
from lab.qc.unit import Stopped
from lab.sound import catalog
from lab.sound.chain import INTERNAL, MULTI_OUT, ROWS, in_scene, routed
from lab.sound.sounds import write_whole

FILE = "rehearsal-setup.json"
SETTINGS = {"firmware": "CorOS", "calibration": "USB round trip", "input": "Guitar input",
            "global_bypass_cab": "Cab bypass", "global_bypass_ir": "IR bypass",
            "scene_block_bypass": "Scene bypass behavior", "enable_dynamic_delay_compensation": "Latency compensation",
            "io": "I/O", "global_eq": "Global EQ", "tempo": "Global tempo"}
ROW_MASKS = {"global_bypass_cab": lambda block, scene: assets.is_cab(block) and block.model not in assets.IR_MODELS,
             "global_bypass_ir": lambda block, scene: block.model in assets.IR_MODELS
             or (assets.is_cab(block) and bool(assets.references(block, scene=scene)))}
TEMPO_CONTROL = 25000


def setup_values(settings, *, firmware, offset, physical_input):
    """Keep the settings relevant to rehearsal. A read without a field leaves that field unknown."""
    found = {"firmware": firmware, "calibration": offset, "input": physical_input}
    general = settings.get("GeneralSettings", {}).get("value", {})
    for field in ROW_MASKS:
        if isinstance(general.get(field), dict):
            found[field] = [bool(general[field].get(f"row{row}")) for row in range(1, ROWS + 1)]
    for field in ("scene_block_bypass", "enable_dynamic_delay_compensation"):
        if field in general:
            found[field] = general[field]
    io = settings.get("IOSettings", {}).get("value", {})
    ports = io.get("settings", {})
    observed_ports = {}
    for port in ("in_port", "out_port", "hp_port", "usb_port"):
        values = ports.get(port)
        if isinstance(values, list):
            observed_ports[port] = sorted(({key: value for key, value in setting.items() if key != "plugged"}
                                           for setting in values), key=lambda setting: sorted(setting.items()))
        elif isinstance(values, dict):
            observed_ports[port] = {key: value for key, value in values.items() if key != "plugged"}
    observed_ports.update({key: io[key] for key in ("xlr1_2_linked", "out3_4_linked") if key in io})
    if observed_ports:
        found["io"] = observed_ports
    eq = settings.get("GlobalEQ", {}).get("value", {})
    if "parameters" in eq or "bypassed" in eq:
        found["global_eq"] = {"bypassed": eq.get("bypassed"), "parameters": sorted(
            eq.get("parameters", []), key=lambda entry: entry.get("parameter_index", 0))}
    tempo = settings.get("GlobalTempo", {}).get("value", {}).get("params", ())
    rates = next((entry.get("param_values", ()) for entry in tempo if entry.get("index", 0) == 0), ())
    if rates and "float_value" in rates[0]:
        found["tempo"] = round(catalog.to_display(TEMPO_CONTROL, 0, rates[0]["float_value"]), 2)
    return {key: value for key, value in found.items() if value is not None}


def accept(folder, setup):
    """Remember an explicitly accepted report for comparison, retaining an unreadable original."""
    previous = accepted(folder) or {}
    if previous.get("firmware") == setup.get("firmware"):
        setup = {**previous, **setup}
    write_whole(Path(folder) / FILE, json.dumps({"setup": setup}, indent=1))


def accepted(folder):
    try:
        record = json.loads((Path(folder) / FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    setup = record.get("setup") if isinstance(record, dict) else None
    if (not isinstance(setup, dict)
            or any(key in setup and (not isinstance(setup[key], list) or len(setup[key]) != ROWS
                                     or any(type(flag) is not bool for flag in setup[key])) for key in ROW_MASKS)
            or any(key in setup and not isinstance(setup[key], dict) for key in ("global_eq", "io"))
            or ("tempo" in setup and not isinstance(setup["tempo"], (int, float)))):
        raise ValueError("The accepted rehearsal setup could not be read.")
    return setup


def _scene_bypass_matters(block):
    return bool(block.stomp) or isinstance(block.bypass, tuple) and len(set(block.bypass)) > 1


def signal_context(setup, chain, scene=None):
    """The observed controls relevant to a USB replay of this chain. Stage output EQ is checked separately."""
    keys = ("firmware", "calibration", "enable_dynamic_delay_compensation")
    observed = {key: setup[key] for key in keys if key in setup}
    for key, applies in ROW_MASKS.items():
        if key not in setup:
            continue
        scenes = _used_scenes(chain) if scene is None else (scene,)
        rows = {row for row, _, block in chain.blocks if any(not in_scene(block.bypass, part) and applies(block, part)
                                                           for part in scenes)}
        if rows:
            observed[key] = {str(row + 1): setup[key][row] for row in sorted(rows)}
    if "scene_block_bypass" in setup and any(_scene_bypass_matters(block) for _, _, block in chain.blocks):
        observed["scene_block_bypass"] = setup["scene_block_bypass"]
    return observed


def _used_scenes(chain):
    return range(max(1, chain.scenes_in_use()))


def _location(song, chain, scenes, row=None, column=None):
    return {"song": song, "scenes": [chain.labels[scene] or "ABCDEFGH"[scene] for scene in scenes],
            "row": None if row is None else row + 1, "block": None if column is None else column + 1}


def _changes(setup, previous, songs):
    if previous is None:
        return []
    result = []
    for field in SETTINGS:
        if field not in setup or field not in previous:
            continue
        before, after = previous[field], setup[field]
        if before == after:
            continue
        if field in ROW_MASKS:
            for row, (old, new) in enumerate(zip(before, after)):
                if old == new:
                    continue
                places = []
                for song, chain, _ in songs:
                    if chain is None:
                        continue
                    for r, column, block in chain.blocks:
                        if r == row:
                            active = [scene for scene in _used_scenes(chain)
                                      if not in_scene(block.bypass, scene) and ROW_MASKS[field](block, scene)]
                            if active:
                                places.append(_location(song, chain, active, row, column))
                result.append({"field": field, "row": row + 1, "before": old, "after": new, "places": places})
        else:
            places = [_location(song, chain, _used_scenes(chain), row, column)
                      for song, chain, _ in songs if chain is not None
                      for row, column, block in chain.blocks if _scene_bypass_matters(block)] \
                if field == "scene_block_bypass" else []
            result.append({"field": field, "before": before, "after": after, "places": places})
    return result


def _routes(chain, physical_input):
    played = routed(chain, physical_input, MULTI_OUT)
    fed = {r for r, row in enumerate(played.rows) if row.inlet not in INTERNAL}
    for _ in range(ROWS):
        links = {played.rows[r].outlet for r in fed} & (INTERNAL - {0})
        fed |= {r for r, row in enumerate(played.rows) if row.inlet in links}
    return [played.rows[r] for r in sorted(fed) if played.rows[r].outlet not in INTERNAL]


def _asset_index(listing):
    listing = listing or {}
    available = {(asset.kind, asset.key.casefold()): asset for asset in assets.from_listing(listing)}
    roots = {root: next((folder for folder in listing.get(part, ()) if folder.get("key") == root), None)
             for root, part in ((assets.IR_ROOT, "irs"), (assets.CAPTURE_ROOT, "captures"))}
    return available, roots


def _asset_problem(bound, available, roots):
    match = available.get((bound.kind, bound.key.casefold()))
    if match:
        if bound.kind == "capture" and match.capture_version != bound.capture_version:
            return "version unknown" if match.capture_version is None else f"V{match.capture_version} is installed"
        return None
    root = roots[assets.IR_ROOT if bound.kind == "ir" else assets.CAPTURE_ROOT]
    if root is None or "files" not in root or any((file.get("key") or "").casefold() == bound.key.casefold()
                                                  for file in root["files"]):
        return "availability unknown"
    return "missing"


def _dependencies(songs, listing, physical_input):
    available, roots = _asset_index(listing)
    issues = []
    for song, chain, reason in songs:
        if chain is None:
            issues.append({"song": song, "problem": reason})
            continue
        scenes = _used_scenes(chain)
        outputs = _routes(chain, physical_input)
        if not outputs:
            issues.append({**_location(song, chain, scenes), "problem": "No route to an output"})
        else:
            muted = [scene for scene in scenes if all(in_scene(dict(row.output).get(catalog.LANE_MUTE, 0.), scene)
                                                      >= .5 for row in outputs)]
            if muted:
                issues.append({**_location(song, chain, muted), "problem": "All routed outputs are muted"})
        for row, column, block in chain.blocks:
            problems = {}
            info = block.info
            if info is None or info.plugin:
                problems[(None, "Model unknown" if info is None else "Plug-in availability unknown")] = list(scenes)
            for scene in scenes:
                uses = assets.references(block, scene=scene)
                for bound in uses:
                    problem = _asset_problem(bound, available, roots)
                    if problem:
                        what = "IR" if bound.kind == "ir" else f"V{bound.capture_version} capture"
                        problems.setdefault((bound.key, f"{what} {bound.name or bound.key} {problem}"), []).append(scene)
                if not uses and (block.model in assets.IR_MODELS or block.model in assets.CAPTURE_MODELS_SET):
                    what = "IR" if block.model in assets.IR_MODELS else "Capture"
                    problems.setdefault((None, f"{what} key unknown"), []).append(scene)
            for (key, problem), affected in problems.items():
                issues.append({**_location(song, chain, affected, row, column), "model": block.name,
                               "key": key, "problem": problem})
    return issues


def review(setup, previous, songs, listing):
    """Compare accepted and observed settings, and locate route or asset problems in the chosen songs."""
    changes = _changes(setup, previous, songs)
    return {"setup": setup, "accepted": previous is not None, "unknown": [key for key in SETTINGS if key not in setup],
            "changes": changes, "can_accept": previous is None or bool(changes or setup.keys() - previous.keys()),
            "issues": _dependencies(songs, listing, setup["input"])}


def observe(engine, songs, *, stop=None):
    """One directory read serves both the unit summary and the asset check."""
    unit, slots = engine.unit, engine.slots

    def check_stop():
        if stop is not None and stop.is_set():
            raise Stopped("Stopped.")

    check_stop()
    settings = discovery.read_settings(unit.device, correlated=False)
    check_stop()
    listing, problem = None, None
    try:
        listing = unit.device.list_directory()
        if listing is None:
            raise RuntimeError("The Quad Cortex directory is unavailable.")
        slots.refresh(listing)
    except discovery.READ_ERRORS as error:
        problem = str(error)
    check_stop()
    setup = setup_values(settings, firmware=unit.firmware, offset=engine.offset, physical_input=engine.physical_input)
    usb = setup.get("io", {}).get("usb_port", {}).get("dry_wet")
    if usb is not None and engine.usb_routing != usb:
        engine.dry_channel, engine.usb_routing = None, usb
    error = None
    try:
        previous = accepted(slots.folder)
    except (OSError, ValueError) as failure:
        previous, error = None, str(failure)
    return {**review(setup, previous, songs, listing), "cached": len(slots.cache_keys) if problem is None else None,
            "directory_problem": problem, "accepted_problem": error}
