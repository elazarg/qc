"""What the kitchen knows: a chain read as a dish, and gear read as ingredients.

The kitchen (`lab.kitchen.screen`) speaks of sound as cooking. Its words, and what each stands for on the desk:

    dish          the sound on the side chosen (A or B: the two plates)
    ingredient    a block of its chain
    course        where an ingredient sits in the dish: the base (drive, amp, cab, capture, IR), the seasoning
                  (compression, EQ, filter, pitch and the rest) and the garnish (modulation, delay, reverb)
    preparation   a way to set an ingredient: a start players use (from `gear.json`), or one of the unit's own
                  named settings
    substitute    another model of the same kind in an ingredient's place
    taste         a Shape knob, by the quality it gives the dish (`TASTES`)
    recipe        a documented sound from the cookbook (`gear.json`'s recipes); the dish's own recipe is its
                  chain written out in order, with the amounts stated and the tastes it was seasoned to
    your recipes  the sounds the player kept (the heart on the desk)
    ideas         what the sous-chef brought when asked: the round's three designs, and three more on request
    too …         what the chef tastes too much of (too hot, too sharp, muddy…), said as a remark in players' words
                  (the desk's ask line takes the same) from a short list (`COMPLAINTS`); the sous-chef's remedy follows
    sous-chef     the app: it helps quietly, or when asked; the player is the chef (docs/KITCHEN.md)

Nothing here draws or writes: the screen draws, and `Studio` changes the sound.
"""

from lab import knowledge
from lab.sound import catalog

COURSES = ("Base", "Seasoning", "Garnish")
BASE = ("Guitar Overdrive", "Bass Overdrive", "Guitar Amplifier", "Bass Amplifier", "Cabsim", "IRLoader",
        "Neural Capture")
GARNISH = ("Modulation", "Morph", "Delay", "Reverb")
# Kinds whose ingredient is a file of the player's (an IR, a capture), or routing: never offered as a substitute.
NOT_SUBSTITUTED = ("IRLoader", "Neural Capture", "Splitter", "Mixer", "Internal Routing", "Lane output",
                   "IOSettings", "InputGateControl", "Tempo", "Loopers", "FX Loop")

# The Shape knobs the kitchen offers, by the taste each gives the dish. The desk's name of each is said on
# hover, so that the two screens can be told apart and matched.
TASTES = (("drive", "Heat"), ("brightness", "Zest"), ("texture", "Grain"), ("punch", "Bite"),
          ("body", "Richness"), ("space", "Aroma"), ("jazz", "Sweetness"))


# What the chef can taste too much of, each after "Too", and the remark in players' words said for it
# (`lab.sound.words`).
COMPLAINTS = (("hot", "too distorted"), ("mild", "too clean"), ("sharp", "harsh"), ("fizzy", "fizzy"),
              ("muddy", "muddy"), ("thin", "thin"), ("dull", "too dark"), ("wet", "too wet"), ("dry", "too dry"))


def course(block):
    """The course an ingredient belongs to."""
    category = getattr(getattr(block, "info", None), "category", "") or ""
    if category.startswith(BASE):
        return "Base"
    if category.startswith(GARNISH):
        return "Garnish"
    return "Seasoning"


def plate(chain):
    """The dish laid out by course, in the chain's order within each: {course: [(row, column, block)]}."""
    laid = {name: [] for name in COURSES}
    for row, column, block in chain.blocks:
        laid[course(block)].append((row, column, block))
    return laid


def tastes(available):
    """The tastes there are for a dish whose chain has these Shape knobs, as (knob key, taste)."""
    return [(key, word) for key, word in TASTES if key in available]


def about(model_id):
    """What the cookbook says of an ingredient: {"real": the gear it models, "says": its character in a line,
    "careful": what to watch out for}. Empty strings where nothing is known."""
    found = knowledge.gear(model_id) or {}
    return {"real": str(found.get("real") or ""),
            "says": str(found.get("voice") or found.get("signature") or found.get("character") or ""),
            "careful": " ".join(str(part) for part in (found.get("poor_at"), found.get("watch_out")) if part)}


def preparations(model_id):
    """The ways to prepare an ingredient, as (name, {control: display value}): the starts players use, then the
    unit's own named settings, each name once."""
    found = knowledge.gear(model_id) or {}
    ways = []
    for start in found.get("starts", ()):
        ways.append((str(start.get("name") or ""), dict(start.get("settings") or {})))
    for role in found.get("roles", ()):
        ways.append((str(role.get("role") or "").replace("_", " "), dict(role.get("settings") or {})))
    ways += list(knowledge.named_settings(model_id).items())
    seen, kept = set(), []
    for name, settings in ways:
        if name and settings and name.casefold() not in seen:
            seen.add(name.casefold())
            kept.append((name, settings))
    return kept


def _family(model_id):
    found = knowledge.gear(model_id) or {}
    return found.get("family") if found.get("kind") == "amp" else None


def goes_with(model_id, others):
    """Why an ingredient goes with the others in the dish (model ids), in the cookbook's words, or ""."""
    mine = knowledge.gear(model_id) or {}
    family = _family(model_id)
    for other in others:
        theirs = knowledge.gear(other) or {}
        for pick in (*theirs.get("boosts", ()), *theirs.get("cabs", ())):
            if pick.get("model") == model_id:
                return str(pick.get("why") or "")
        their_family = _family(other)
        if (their_family and their_family in mine.get("pairs_with", ())
                or family and family in theirs.get("pairs_with", ())):
            name = catalog.model(other).name if catalog.model(other) else str(other)
            return f"Goes with the {name}."
    return ""


def substitutes(block, chain):
    """The models that could take an ingredient's place: the same kind, usable on this unit. Those that go with
    the rest of the dish come first, with why (`goes_with`); then the others by name, with "". As
    [(model, why)]."""
    info = block.info
    if info is None or info.category.startswith(NOT_SUBSTITUTED):
        return []
    others = [found.model for _, _, found in chain.blocks if found is not block and found.model != block.model]
    locked = knowledge.locked()
    kin = [model for model in catalog.models()
           if model.category == info.category and model.id != info.id and model.id not in locked]
    rated = [(model, goes_with(model.id, others)) for model in kin]
    return sorted(rated, key=lambda pair: (not pair[1], pair[0].name.casefold()))


def complaints(available):
    """What a dish whose chain has these Shape knobs can be found too much of, as (word, remark): only those
    with a remedy it can take, so that saying one never becomes a request to the assistant."""
    from lab.sound import words

    usable = set(available)
    return [(complaint, remark) for complaint, remark in COMPLAINTS
            if (reading := words.read(remark)) is not None and words.usable(reading, usable)]


AMOUNTS = 4             # the stated controls of an ingredient its line in a recipe gives


def written(sound):
    """The dish as a recipe: its method, an (ingredient, amounts, left out) line for each block in the chain's
    order, the amounts being the controls it states (`sounds.settings`) as "GAIN 5 · TREBLE 7"; and the tastes it
    was seasoned to, as (taste, position) for every taste turned."""
    from lab.sound.sounds import settings

    method = []
    for _, _, block in sound.chain.blocks:
        stated = list(settings(block).items())[:AMOUNTS]
        amounts = " · ".join(f"{name} {value:g}" if isinstance(value, (int, float)) else f"{name} {value}"
                             for name, value in stated)
        method.append((block, amounts, block.bypass is True))
    seasoned = [(word, sound.knobs[key]) for key, word in TASTES if sound.knobs.get(key)]
    return method, seasoned


def yours(store, at_most=12):
    """The sounds the player kept, newest first: their own recipes."""
    kept = [sound for sound in store.sounds() if "keeper" in sound.marks]
    return kept[::-1][:at_most]


def cookbook():
    """The recipes: documented sounds, each {"target", "aliases", "documented_gear", "chain": [{"block",
    "choice", "settings", "why"}], ...} as `gear.json` holds them."""
    return [recipe for recipe in knowledge.table("gear").get("recipes", []) if recipe.get("target")]
