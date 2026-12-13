"""The player's impulse responses and Neural Captures on the unit, and putting one into a sound.

`listing(engine)` reads them where the unit is held (a host command:
`host.call("lab.qc.assets.listing")`) and remembers them in `assets.json` in the
app's home for `cached` to read without the unit.

What the unit's directory says about them (CorOS 4.1, the same `File` read
that lists the presets):

- Every IR on the unit is a file of the folder `local_ir_root`, with its
  name and a key `CIR_` and hex. Folders such as "My IRs" hold links to
  those files, by key, with blank names. The factory IRs are a folder of
  their own, flagged `is_factory`, whose rows have no key.
- Every capture on the unit is a file of `local_nc_root`, with its name and
  a key of 64 hex characters. A capture also in a factory folder is Neural
  DSP's; one in "Factory Captures V1" or "V2" runs on that version of the
  capture block. The version of the player's own captures is not in the
  directory.
- Cloud downloads that are not in `local_nc_root` are not on the unit.

How a block binds one (the device library's `set_ir` and `set_capture`):

- An IR loader (29001, or 29002 in stereo) holds the IR's key as its
  parameter 2 (IR PATH) and its name as parameter 22 (IR NAME). A readback
  of one holds the same strings at the same places.
- A capture block (14000 for V1, 14001 for V2) holds the capture's key
  followed by its name as parameter 5 (file_name). The key is what binds:
  the name after it is the unit's to fill in, so only the key is compared.
"""

from collections.abc import Mapping
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from lab.sound import catalog
from lab import knowledge
from lab.sound.chain import Block
from lab.qc.unit import Stopped
from lab.sound.sounds import write_whole

FILE = "assets.json"
IR_KEY = re.compile(r"CIR_[0-9a-f]+", re.IGNORECASE)
CAPTURE_KEY = re.compile(r"[0-9a-f]{64}", re.IGNORECASE)
IR_ROOT, CAPTURE_ROOT = "local_ir_root", "local_nc_root"
IR_STEREO = catalog.IR_LOADER_STEREO
IR_MODELS = (catalog.IR_LOADER, IR_STEREO)
IR_PATH, IR_NAME = 2, 22
IR_RIGHT_PATH, IR_RIGHT_NAME = 10, 23
CAPTURE_FILE = 5
CAPTURE_VERSIONS = {1: catalog.CAPTURE_MODELS[0], 2: catalog.CAPTURE_MODELS[1]}
CAPTURE_MODELS_SET = frozenset(catalog.CAPTURE_MODELS)
STEREO_CABS = ("Cabsim Guitar (ST)", "Cabsim Bass (ST)")


@dataclass(frozen=True)
class Asset:
    kind: str                       # "ir" or "capture"
    key: str
    name: str
    source: str = "user"            # "user" or "factory"
    capture_version: int | None = None

    def to_record(self):
        return asdict(self)

    @classmethod
    def from_record(cls, record):
        return cls(record["kind"], record["key"], record.get("name") or "", record.get("source") or "user",
                   record.get("capture_version"))


# ---- Reading the directory ----

def _groups(folders):
    """For each key, the names of the folders that hold it."""
    found = {}
    for folder in folders:
        for row in folder.get("files", []):
            if row.get("key"):
                found.setdefault(row["key"], set()).add(folder.get("name") or "")
    return found


def _local(folders, kind, root, pattern):
    groups = _groups(folders)
    factory = {row.get("key") for folder in folders if folder.get("is_factory") for row in folder.get("files", [])}
    local = next((folder for folder in folders if folder.get("key") == root), {})
    found = {}
    for row in local.get("files", []):
        name, key = (row.get("name") or "").strip(), row.get("key") or ""
        if not name or not pattern.fullmatch(key):
            continue
        version = None
        if kind == "capture":
            versions = [number for number in (1, 2) if f"Factory Captures V{number}" in groups.get(key, ())]
            version = versions[0] if len(versions) == 1 else None
        found[key] = Asset(kind, key, name, "factory" if key in factory else "user", version)
    return list(found.values())


def from_listing(listing):
    """The IRs and captures on the unit, from a directory listing: the player's first, then by name."""
    listing = listing or {}
    rows = (_local(listing.get("irs", []), "ir", IR_ROOT, IR_KEY)
            + _local(listing.get("captures", []), "capture", CAPTURE_ROOT, CAPTURE_KEY))
    return sorted(rows, key=lambda asset: (asset.kind, asset.source != "user", asset.name.casefold(), asset.key))


def _path(folder):
    return Path(folder) / FILE if folder is not None else knowledge.home() / FILE


def listing(engine, *, stop=None, folder=None):
    """Read the unit's IRs and captures where the unit is held, remember them, and return them as records.

    A listing with neither the IR nor the capture library is a read that
    failed: it raises and what was read before is kept.
    """
    if stop is not None and stop.is_set():
        raise Stopped("Stopped.")
    device = engine.unit.device
    return remember_listing(device.list_directory(), getattr(device, "firmware", None), folder=folder)


def remember_listing(found, firmware, *, folder=None, complete=False):
    """Keep asset records from an existing directory read. A shared read requires both complete roots."""
    found = found or {}
    parts = (("irs", IR_ROOT), ("captures", CAPTURE_ROOT))
    if complete:
        if not all(any(row.get("key") == root and isinstance(row.get("files"), list) for row in found.get(part, []))
                   for part, root in parts):
            return None
    elif not any(row.get("key") in (IR_ROOT, CAPTURE_ROOT) for part, _ in parts for row in found.get(part, [])):
        raise RuntimeError("The Quad Cortex did not list its IRs and captures. Those read before were kept.")
    records = [asset.to_record() for asset in from_listing(found)]
    path = _path(folder)
    if path.exists() and cached(folder) is None:
        raise OSError("The asset cache could not be read. It was left alone.")
    path.parent.mkdir(parents=True, exist_ok=True)
    write_whole(path, json.dumps({"read": datetime.now(timezone.utc).isoformat(),
                                 "firmware": firmware, "assets": records}, indent=1))
    return records


def cached(folder=None):
    """The assets from the last read, or None when none has been read. `folder` defaults to the app's home."""
    try:
        record = json.loads(_path(folder).read_text(encoding="utf-8"))
        rows = record["assets"]
        return [Asset.from_record(item) for item in rows] if isinstance(rows, list) else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


# ---- Blocks ----

def _check(asset, version=None):
    if asset.kind == "ir":
        if not IR_KEY.fullmatch(asset.key or ""):
            raise ValueError(f"{asset.name or 'This IR'} has no key on the unit, so it cannot be loaded.")
        return None
    if asset.kind == "capture":
        if not CAPTURE_KEY.fullmatch(asset.key or ""):
            raise ValueError(f"{asset.name or 'This capture'} has no key on the unit, so it cannot be loaded.")
        version = version if version is not None else asset.capture_version
        if version not in CAPTURE_VERSIONS:
            raise ValueError(f"Say whether {asset.name or 'the capture'} is a V1 or a V2 capture: "
                             "the unit does not say for the player's own captures.")
        return version
    raise ValueError("Choose an IR or a capture.")


def block_for(asset, *, stereo=False, version=None):
    """The block that loads an asset: an IR loader holding the IR, or the capture block of its version."""
    found = _check(asset, version)
    if asset.kind == "ir":
        return _load_ir(Block(IR_STEREO if stereo else catalog.IR_LOADER), asset)
    return Block(CAPTURE_VERSIONS[found], ((CAPTURE_FILE, asset.key + asset.name),))


def _load_ir(block, asset):
    block = block.set(IR_PATH, asset.key).set(IR_NAME, asset.name)
    if block.model == IR_STEREO:
        block = block.set(IR_RIGHT_PATH, asset.key).set(IR_RIGHT_NAME, asset.name).set(0, 0.).set(8, 0.)
    return block


def preferred_ir(known):
    """The user's requested ML Sound Lab starting point, only when actually installed."""
    found = [asset for asset in known if asset.kind == "ir" and asset.source == "user"
             and "ml sound lab" in asset.name.casefold() and IR_KEY.fullmatch(asset.key)]
    return min(found, key=lambda asset: ("best ir in the world" not in asset.name.casefold(), asset.name.casefold()),
               default=None)


def key_index(known):
    """Look up the unit's assets by key, reusing an index already built for the same scan."""
    return known if isinstance(known, Mapping) else {asset.key.casefold(): asset for asset in known}


def _bound(block, by_key, scene):
    if block.model in IR_MODELS:
        key = block.get(IR_PATH, scene)
        if isinstance(key, str) and IR_KEY.fullmatch(key):
            name = block.get(IR_NAME, scene)
            return by_key.get(key.casefold()) or Asset("ir", key, name if isinstance(name, str) else "")
    if block.model in CAPTURE_MODELS_SET:
        text = block.get(CAPTURE_FILE, scene)
        if isinstance(text, str) and CAPTURE_KEY.fullmatch(text[:64]):
            version = next(number for number, model in CAPTURE_VERSIONS.items() if model == block.model)
            found = by_key.get(text[:64].casefold())
            return replace(found, capture_version=version) if found else Asset("capture", text[:64], text[64:],
                                                                               "user", version)
    return None


def bound(block, known=(), *, scene=0):
    """The primary asset a loader or capture holds. `known` supplies names and sources."""
    if block is None or (block.model not in IR_MODELS and block.model not in CAPTURE_MODELS_SET):
        return None
    return _bound(block, key_index(known), scene)


def references(block, known=(), *, scene=None):
    """Assets used by a block in one scene or in all eight, including both cab mics or stereo loader slots."""
    direct = block.model in IR_MODELS or block.model in CAPTURE_MODELS_SET
    info = block.info if not direct else None
    if not direct and not (info and info.is_stock_cab):
        return []
    paths = catalog.CAB_IR_SLOTS if not direct else ((IR_RIGHT_PATH, IR_RIGHT_NAME),) if block.model == IR_STEREO else ()
    by_key = key_index(known)
    if scene is None:
        binding_params = {index for path in paths for index in path}
        if block.model in IR_MODELS:
            binding_params.update((IR_PATH, IR_NAME))
        elif block.model in CAPTURE_MODELS_SET:
            binding_params.add(CAPTURE_FILE)
        varying = any(index in binding_params and isinstance(value, tuple) for index, value in block.params)
        scenes = range(8) if varying else (0,)
    else:
        scenes = (scene,)
    found = {}
    for index in scenes:
        asset = _bound(block, by_key, index) if direct else None
        if asset:
            found[asset.key.casefold()] = asset
        for path, label in paths:
            key = block.get(path, index)
            if isinstance(key, str) and IR_KEY.fullmatch(key):
                name = block.get(label, index)
                found[key.casefold()] = by_key.get(key.casefold()) or Asset(
                    "ir", key, name if isinstance(name, str) else "")
    return list(found.values())


# ---- Putting one into a sound ----

def is_cab(block):
    info = block.info if block is not None else None
    return bool(info) and (info.category.startswith("Cabsim") or block.model in IR_MODELS)


def is_amp(block):
    info = block.info if block is not None else None
    return bool(info) and (info.category.endswith("Amplifier") or block.model in CAPTURE_MODELS_SET)


def with_ir(chain, asset, *, keep_cab=False):
    """Put the IR in each cab path and describe the change.

    With `keep_cab`, a stock cab keeps its controls and uses both mic slots.
    An existing IR Loader keeps its settings. Other cabs are replaced by an IR Loader.
    """
    if asset.kind != "ir":
        raise ValueError("Choose an IR to put in place of the cab.")
    _check(asset)
    cabs = [(r, column, block) for r, column, block in chain.blocks if is_cab(block)]
    if not cabs:
        raise ValueError("This sound has no cab to replace. A capture that includes its cab needs no IR.")
    replaced = []
    native = []
    for r, column, block in cabs:
        if keep_cab and block.model in IR_MODELS:
            chain = chain.with_block(r, column, _load_ir(block, asset))
            native.append(block.name)
            continue
        if keep_cab and block.info and block.info.is_stock_cab:
            for selector, _ in catalog.CAB_IR_SLOTS:
                block = block.set(selector, asset.key)
                if block.info.category in STEREO_CABS:
                    block = block.set(selector - 1, 0.)
            chain = chain.with_block(r, column, block)
            native.append(block.name)
            continue
        stereo = block.model == IR_STEREO or block.info.category in STEREO_CABS
        chain = chain.with_block(r, column, replace(block_for(asset, stereo=stereo), bypass=block.bypass))
        replaced.append(block.name if block.model not in IR_MODELS else (bound(block) or asset).name or block.name)
    if native:
        said = f"Put the IR {asset.name} in " + " and ".join(native) + "."
        if replaced:
            said += " Replaced " + " and ".join(replaced) + " with an IR Loader."
    elif len(replaced) == 1:
        said = f"Replaced the cab ({replaced[0]}) with the IR {asset.name}."
    else:
        said = f"Replaced both cabs ({' and '.join(replaced)}) with the IR {asset.name}."
    return chain, said


def with_capture(chain, asset, *, has_cab, version=None):
    """The chain with its amp replaced by a capture block holding `asset`, in the same place, and its cab
    removed too when the capture includes one. Returns (chain, what changed in words). Raises ValueError with
    the reason when it cannot."""
    if asset.kind != "capture":
        raise ValueError("Choose a capture to put in place of the amp.")
    if type(has_cab) is not bool:
        raise ValueError("Say whether the capture includes its cab.")
    found = _check(asset, version)
    amps = [(r, column, block) for r, column, block in chain.blocks if is_amp(block)]
    if not amps:
        raise ValueError("This sound has no amp to replace.")
    if len(amps) > 1:
        raise ValueError("This sound blends two amps. A capture takes the place of one; start from a sound with one amp.")
    r, column, amp = amps[0]
    chain = chain.with_block(r, column, replace(block_for(asset, version=found), bypass=amp.bypass))
    cabs = [(row, col, block) for row, col, block in chain.blocks if is_cab(block)]
    if has_cab:
        for row, col, _ in cabs:
            chain = chain.with_block(row, col, None)
        said = f"Replaced the amp ({amp.name}) " + (f"and the cab with the capture {asset.name}." if cabs else
                                                    f"with the capture {asset.name}, which includes its cab.")
    else:
        if not cabs:
            raise ValueError(f"{asset.name} needs a cab after it, and this sound has none. "
                             "Use a capture that includes its cab, or start from a sound with a cab.")
        said = f"Replaced the amp ({amp.name}) with the capture {asset.name}."
    return chain, said
