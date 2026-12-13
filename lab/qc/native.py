"""A native grid from a single local preset, reusable only for that exact sound.

The working preset keeps the build slot's identity. Never import another
preset's file information, MIDI commands or tempo into a desk sound.
"""

from copy import deepcopy

from google.protobuf.message import DecodeError
from qc_mcp import leveling, protocol

from lab.qc import assets
from lab.qc.unit import CEILING_DB
from lab.sound import catalog
from lab.sound.chain import COLUMNS, ROWS, SCENES, from_preset
from lab.sound.sounds import write_whole


FIRMWARE = "4.1.1"
# Other inputs, dependencies and internal controls need more than the four lane routes can tell us.
EXCLUDED = {"FX Loop", "Loopers", "Synth", "IRLoaders", "Neural Capture", "Neural Capture Internal",
            "IOSettings Internal", "InputGateControl", "Internal Routing", "Lane output control",
            "Mixer", "Splitter", "Tempo control"}
GRID = ("chains", "bypass", "scene_labels", "stomp_mode_assignments", "stomp_is_momentary",
        "layout_code_1", "layout_code_2", "recompile_code_1", "recompile_code_2", "side_chain_follow_exists")


def complete(preset):
    """Require the shape of a full unit read. A partial Grid update cannot be reused here."""
    if (list(preset.modified_version) != [FIRMWARE] or len(preset.chains) != ROWS
            or len(preset.bypass) != ROWS or len(preset.scene_labels) != SCENES
            or len(preset.layout_code_1) != 1 or len(preset.layout_code_2) != 1):
        return False
    for row, (lane, flags) in enumerate(zip(preset.chains, preset.bypass)):
        splitters = 1 if row in (0, 2) else 0
        if (len(lane.models) != COLUMNS or len(flags.colBypass) != COLUMNS
                or any(len(cell.sceneBypass) != SCENES for cell in flags.colBypass)
                or any(len(field) != splitters for field in (lane.split_control_points, lane.mixer, lane.splitter))
                or len(lane.output_control) != 1 or len(lane.output_control[0].params) != 5):
            return False
        # Check every stored level, even the seven inactive values when scene mode is off.
        volume = lane.output_control[0].params[catalog.LANE_VOLUME]
        if (volume.expression or len(volume.param_values) != SCENES
                or any(v.WhichOneof("value") != "float_value" or not 0 <= v.float_value <= leveling.norm_of(CEILING_DB)
                       for v in volume.param_values)):
            return False
        for model in lane.models:
            if not model.hash:
                continue
            info = catalog.model(model.hash)
            if (not info or info.plugin or info.category in EXCLUDED
                    or len(model.params) != info.bypass_index
                    or any(len(p.param_values) != SCENES for p in model.params)):
                return False
    return not any(assets.references(block) for _, _, block in from_preset(preset).blocks)


def _grid(preset):
    """Only grid fields can cross from an import into a working preset."""
    result = deepcopy(preset)
    result.DiscardUnknownFields()
    for field, _ in result.ListFields():
        if field.name not in GRID:
            result.ClearField(field.name)
    return result


def keep(folder, preset):
    """Keep a private copy for the next build. Leave an existing copy alone, even if damaged."""
    if not complete(preset):
        return False
    grid = _grid(preset)
    grid.modified_version.append(FIRMWARE)
    path = folder / "grids" / (from_preset(grid).slot_key() + ".pb")
    data = grid.SerializeToString(deterministic=True)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            return path.read_bytes() == data
        write_whole(path, data)
    except OSError:
        return False
    return True


def read(folder, key):
    """A missing or unreadable copy is a normal build, as is a sound edited since import."""
    try:
        data = (folder / "grids" / (key + ".pb")).read_bytes()
        grid = protocol.message_class("RecallPreset", "4.1")().preset
        grid.ParseFromString(data)
        if complete(grid) and from_preset(grid).slot_key() == key:
            return grid
    except (OSError, DecodeError, ValueError):
        pass
    return None


def sends_midi(preset):
    return any(msg.type for msg in (*preset.midi_messages, *preset.midi_messages_general,
                                    *preset.midi_messages_general_v2))


def on_build(source, base, wanted):
    """Put a native grid into the current build preset with every input disconnected."""
    if not complete(source) or sends_midi(base):
        return None
    target = deepcopy(base)
    for field in GRID:
        target.ClearField(field)
    target.MergeFrom(_grid(source))
    for lane in target.chains:
        lane.in_portid = 0
    return target if from_preset(target) == wanted else None
