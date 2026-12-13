"""Assemble a new design using the defaults of blocks freshly added by the unit.

Defaults are learned only between a verified empty grid and its first parameter
edit. Never learn from an import, a saved preset or a finished sound. Keep the
whole model, including typed cab selectors and the values outside the catalog.
"""

from copy import deepcopy
from hashlib import sha256

from google.protobuf.message import DecodeError

from lab.qc import native
from lab.sound import catalog
from lab.sound.chain import COLUMNS, MULTI_OUT, SCENES, differences, from_preset
from lab.sound.sounds import write_whole


def eligible(base, wanted):
    """A serial path on each row pair, with all inputs off and known block types."""
    if (not wanted.blocks or not native.complete(base) or native.sends_midi(base)
            or base.stomp_mode_assignments or base.stomp_is_momentary
            or any(base.recompile_code_1) or any(base.recompile_code_2)
            or any(row.split for row in from_preset(base).rows)):
        return False
    for r, row in enumerate(wanted.rows):
        if (row.inlet or row.outlet not in (0, 14, MULTI_OUT) or row.split or (r % 2 and row.blocks)
                or any(i not in (catalog.LANE_VOLUME, catalog.LANE_MUTE) for i, _ in row.output)):
            return False
    switches = {}
    for _, _, block in wanted.blocks:
        info = block.info
        if (not info or info.plugin or info.category in native.EXCLUDED or block.expression
                or any(not 0 <= index < len(info.params) for index, _ in block.params)):
            return False
        for switch, kind, momentary in block.stomp:
            if (kind != "primary" or not 0 <= switch < 8
                    or switches.setdefault(switch, momentary) != momentary):
                return False
    return True


def _model_path(folder, model):
    return folder / "block-defaults" / native.FIRMWARE / f"{model}.model"


def _layout_path(folder, models):
    # A row can move to the other pair and gaps need no processor. Block order matters.
    sequence = "-".join(str(model) for model in models)
    return folder / "block-defaults" / native.FIRMWARE / f"{sequence}.layout"


def _keep(path, data):
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            write_whole(path, sha256(data).digest() + data)
    except OSError:
        pass    # A local cache failure must not prevent playing the sound.


def _read(path):
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    return raw[32:] if raw[:32] == sha256(raw[32:]).digest() else None


def _fresh(cell):
    """The stored values of a newly placed block, before any assignments or edits."""
    info = catalog.model(cell.hash)
    return (info and not info.plugin and info.category not in native.EXCLUDED
            and len(cell.params) == info.bypass_index and not cell.sidechain_sink_flag
            and not cell.sidechain_source_flag and not cell.expression_bypass_info
            and not any(control.expression for control in cell.bypass_expression)
            and all(not p.expression and not p.scene_mode and len(p.param_values) == SCENES
                    and p.param_values[0].WhichOneof("value") in ("float_value", "string_value")
                    and all(v == p.param_values[0] for v in p.param_values) for p in cell.params))


def learn(folder, placed):
    """Record defaults and the processor assignment the unit chose for each ordered row."""
    if not native.complete(placed):
        return
    for r, layout in ((0, placed.layout_code_1), (2, placed.layout_code_2)):
        cells = [cell for cell in placed.chains[r].models if cell.hash]
        if (not cells or any(cell.hash for cell in placed.chains[r + 1].models)
                or not all(_fresh(cell) for cell in cells)):
            continue
        for cell in cells:
            _keep(_model_path(folder, cell.hash), cell.SerializeToString(deterministic=True))
        _keep(_layout_path(folder, [cell.hash for cell in cells]), layout[0].to_bytes(4, "little"))


def _defaults(folder, model, message):
    data = _read(_model_path(folder, model))
    if data is None:
        return None
    try:
        cell = message.FromString(data)
    except DecodeError:
        return None
    return cell if cell.hash == model and _fresh(cell) else None


def _values(params, values):
    """Set only numerical controls, preserving all eight entries even for a shared value."""
    for index, value in values:
        param = params[index]
        if len(param.param_values) != SCENES or param.expression:
            return False
        param.scene_mode = isinstance(value, tuple)
        entries = value if param.scene_mode else (value,) * SCENES
        for stored, number in zip(param.param_values, entries):
            if (stored.WhichOneof("value") != "float_value" or not isinstance(number, float)
                    or not 0 <= number <= 1):
                return False
            stored.float_value = number
    return True


def generate(folder, base, wanted, *, placed=False, decline=None):
    """Return a full working preset, or None when the ordinary builder should continue.

    Use only recorded processor assignments. A CPU cost estimate cannot
    predict the layout the unit will actually choose, even for a row that
    appears to fit on one processor.
    """
    def refused(reason):
        if decline is not None:
            decline(reason)
        return None

    if not eligible(base, wanted):
        return refused("unsupported sound or build grid")
    grid = deepcopy(base)
    grid.scene_labels[:] = wanted.labels
    for r, (lane, row) in enumerate(zip(grid.chains, wanted.rows)):
        if not placed and r % 2 == 0:
            ids = [block.model for _, block in row.blocks]
            recorded = _read(_layout_path(folder, ids)) if ids else bytes(4)
            if recorded is None or len(recorded) != 4:
                return refused("row layout unavailable")
            layout = grid.layout_code_1 if r == 0 else grid.layout_code_2
            layout[0] = int.from_bytes(recorded, "little")
        lane.in_portid, lane.out_portid = 0, row.outlet
        if not _values(lane.output_control[0].params, row.output):
            return refused("unsupported row controls")
        for c in range(COLUMNS):
            cell, block = lane.models[c], row.cells[c]
            flags = grid.bypass[r].colBypass[c]
            flags.Clear()
            for _ in range(SCENES):
                flags.sceneBypass.add()
            if block is None:
                cell.Clear()
                cell.hash = 0
                cell.notify_flag = cell.sidechain_source_flag = cell.sidechain_sink_flag = False
                continue
            if not placed:
                default = _defaults(folder, block.model, type(cell))
                if default is None:
                    return refused("block defaults unavailable")
                cell.CopyFrom(default)
            if cell.hash != block.model or not _fresh(cell) or not _values(cell.params, block.params):
                return refused("unsupported block controls or defaults")
            flags.sceneMode = isinstance(block.bypass, tuple)
            if flags.sceneMode and len(block.bypass) != SCENES:
                return refused("incomplete scene bypass values")
            for i, flag in enumerate(flags.sceneBypass):
                flag.bypass = block.bypass[i] if flags.sceneMode else block.bypass
            for switch, _, momentary in block.stomp:
                assignment = grid.stomp_mode_assignments.add(type=0)
                if r:
                    assignment.row = r
                if c:
                    assignment.column = c
                if switch:
                    assignment.stomp_index = switch
                grid.stomp_is_momentary[switch] = momentary
    actual = from_preset(grid)
    if native.complete(grid) and actual.labels == wanted.labels and not differences(actual, wanted):
        return grid
    return refused("generated grid does not match the sound")
