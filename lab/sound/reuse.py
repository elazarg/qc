"""Place a known block or a self-contained row into a different sound."""

from lab import knowledge
from lab.qc import assets, native
from lab.sound.chain import COLUMNS, INTERNAL


def transplant(source, target, source_row, source_column, destination, *, inventory=None):
    """Return a new chain with one addition. Raise with the reason if it cannot be carried intact."""
    if source.native_only or target.native_only:
        raise ValueError("This sound has controls Tone Lab cannot copy. Edit it in Cortex Control.")
    origin, row = source.rows[source_row], target.rows[destination]
    if source_column is None:
        if (not origin.blocks or origin.split or origin.inlet in INTERNAL or origin.outlet in INTERNAL
                or (source_row % 2 and source.rows[source_row - 1].split)):
            raise ValueError("Choose a row with its own input and output and no split.")
        if row.blocks or row.split or row.route != (0, 0) or (
                destination % 2 and target.rows[destination - 1].split):
            raise ValueError(f"Row {destination + 1} on B is in use.")
        additions = [block for _, block in origin.blocks]
        changed = target.with_row(destination, origin)
    else:
        if (not row.blocks or row.outlet in INTERNAL or row.split
                or (destination % 2 and target.rows[destination - 1].split)):
            raise ValueError(f"Choose a row on B with its own output and no split.")
        block = origin.cells[source_column]
        column = row.blocks[-1][0] + 1
        if block is None or column >= COLUMNS:
            raise ValueError(f"Row {destination + 1} has no free place at its end.")
        additions = [block]
        changed = target.with_block(destination, column, block)

    _controls(additions, target)
    _bindings(additions, inventory)
    first = destination // 2 * 2
    load = knowledge.weigh(block.model for r, _, block in changed.blocks if r in (first, first + 1))
    if not load.fits:
        raise ValueError(f"There is not enough processing for this on row {destination + 1}.")
    if load.unknown:
        raise ValueError(f"Processing needed on row {destination + 1} is unknown.")
    return changed


def _controls(additions, target):
    """An existing footswitch or pedal assignment on B should not acquire another job."""
    switches = {index for _, _, block in target.blocks for index, _, _ in block.stomp}
    pedals = {pedal for _, _, block in target.blocks for _, pedal, _, _ in block.expression}
    for block in additions:
        if any(switch in switches for switch, _, _ in block.stomp):
            raise ValueError(f"{block.name} uses a footswitch already assigned on B.")
        if any(pedal in pedals for _, pedal, _, _ in block.expression):
            raise ValueError(f"{block.name} uses an expression pedal already assigned on B.")


def _bindings(additions, inventory):
    known = {(asset.kind, asset.key.casefold()): asset for asset in (inventory or ())}
    device = knowledge.table("device")
    for block in additions:
        info = block.info
        if not info or block.model in knowledge.locked():
            raise ValueError(f"{block.name} is unavailable on the Quad Cortex.")
        if info.plugin and info.plugin not in (device.get("plugins") or ()) and not (
                device.get("models", {}).get(str(info.id), {}).get("available")):
            raise ValueError(f"The plug-in for {block.name} has no confirmed licence on the Quad Cortex.")
        bindings = assets.references(block, inventory or ())
        if not bindings and info.category in native.EXCLUDED:
            raise ValueError(f"{block.name} depends on routing, controls or an asset that cannot be copied.")
        for asset in bindings:
            name = asset.name or asset.key
            if inventory is None:
                raise ValueError(f"Read the IR and capture lists before copying {block.name}.")
            installed = known.get((asset.kind, asset.key.casefold()))
            if installed is None:
                raise ValueError(f"{name} is missing from the last Quad Cortex asset list.")
            if asset.capture_version and installed.capture_version != asset.capture_version:
                raise ValueError(f"{name} is listed without confirmation of V{asset.capture_version}.")
