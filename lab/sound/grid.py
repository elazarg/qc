"""Identity of the fields a native QC grid can carry beyond the editable rows."""

from copy import deepcopy
from hashlib import sha256


GRID = ("chains", "bypass", "scene_labels", "stomp_mode_assignments", "stomp_is_momentary",
        "layout_code_1", "layout_code_2", "recompile_code_1", "recompile_code_2", "side_chain_follow_exists")


def retained(preset):
    """Only grid fields can cross from an import into a working preset."""
    result = deepcopy(preset)
    result.DiscardUnknownFields()
    for field, _ in result.ListFields():
        if field.name not in GRID:
            result.ClearField(field.name)
    return result


def fingerprint(preset):
    """The complete retained grid, including its routes and labels, as read back from the unit."""
    return sha256(retained(preset).SerializeToString(deterministic=True)).hexdigest()


def source_key(preset, *, native_only):
    """Bind a full source to a sound even when the desk cannot express all the controls.

    Disconnecting inputs and renaming scenes must leave this part of the key intact. Both
    are already covered by the editable rows and labels. Older partial reads may have no layout.
    """
    if not (native_only or preset.layout_code_1 or preset.layout_code_2 or any(
            lane.combined_splitter or lane.input_control for lane in preset.chains)):
        return ""
    grid = retained(preset)
    grid.ClearField("scene_labels")
    for lane in grid.chains:
        lane.ClearField("in_portid")
    return sha256(grid.SerializeToString(deterministic=True)).hexdigest()
