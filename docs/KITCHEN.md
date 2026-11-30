# The kitchen, taken seriously

*Suppose our sense of taste were a sense of sound.* A guitar tone would then be a flavour, a chain a way of
cooking, and the player a cook who tastes as they go. The first kitchen (`lab/kitchen`) renamed the desk's
parts instead: blocks became ingredients, block categories became courses, Shape knobs became tastes. It kept
the engineer's divide (what the blocks are) and gave it a cook's words.

## Who cooks

**The player is the chef.** The app is the kitchen and a sous-chef: it helps in whatever way it can, as
unnoticeably as it can, or when it is asked. It does not cook for the player, and it does not serve them: there
are no "chef's specials" and no dishes to send back. What it does on its own (listening, matching levels,
keeping every take) stays quiet, and its results are there when the chef looks; what is prominent or costly
(three ideas from the sous-chef, walking the line, tasting after every turn) happens when the chef asks.

Everything below is read in that light.

## What a cook thinks in

A cook does not think in appliances. A cook thinks in what the eater will perceive, and in what each technique
does to that perception. This page carries the analogy over at that level: what holds, why it holds, what the
app already measures for it, and where it breaks. The last section proposes what the kitchen becomes.

## What holds

### 1. Tasting happens over time

A mouthful has a shape in time: the first bite, the middle of the palate, the finish, and its *length* (how
long the finish stays, as wine tasters say). A picked note has the same shape: how it arrives, what it is
while it sounds, and what is left after it.

| On the palate | In the ear | Measured by the app |
|---|---|---|
| First bite | The onset of a picked note | `first_rise_ms`, `attack_ms` (and played softer) |
| Middle palate | The note while it sounds: weight, evenness, saturation | `low_end_db`, `compression`, `band_levels_db`, `probe.distortion_db` |
| Finish and length | What rings after the note: room, echoes, tail | `probe.late_energy_db`, `tail_db`, `probe.echo_ms` / `echo_db` |

This is the divide the kitchen should draw, and it is the player's own: "the attack is too spiky", "it has no
body", "the tail is washy". The Shape knobs fall into it without being forced: Pick attack and Pick bite act on
the first bite; Distortion, Body, Evenness, Mids on the middle; Space, Room, Echoes, Tail length on the finish.

### 2. A few basic qualities that balance one another

Cooks balance a handful of qualities, and know which one answers which: acid cuts fat, salt lifts everything,
heat masks subtlety. Tone has its own few, with the same kind of relations:

| Quality | Its sound | Measured | What it answers |
|---|---|---|---|
| Heat | Saturation: harmonics added by playing harder | `probe.distortion_db` | Heat hides touch: with more, softer playing cleans up less (`cleans_up_db`) |
| Acidity | Brightness: the highs against the body | `brightness_db` | Cuts richness, as acid cuts fat: a bright tone reads tighter |
| Richness | Low end: weight that carries the rest | `low_end_db` | Too much, with heat, turns to mud |
| Clarity | Notes of a chord staying apart, as a clear broth against a cloudy one | `probe.intermod_db` | Lost to heat and richness together |
| Grain | Smooth against coarse: high harmonic orders against low | `probe.order_balance_db` | Coarse grain reads as fizz |

A dish is *balanced* when none of them shouts. Balance is a relation, so the kitchen should show the
qualities together, as one profile against what was asked for, not as separate sliders.

### 3. The produce decides the seasoning

The same recipe tastes different with different produce, and cooks taste the raw produce first. Here the
produce is the guitar, its pickup setting and the hand playing it (the instrument chosen in the top row, the
guitar profile, the phrase). A Strat's neck pickup needs other seasoning than a humbucker at the bridge. The
dry phrase is the raw produce, and tasting it is a legitimate step.

### 4. Bite size: how it answers the hand

A dish can taste different in a small bite and a big one; some cooking stays firm to the bite. A tone answers
the hand: softer playing may clean up, darken, or stay the same. The app measures this already (the
`played softer` readings and `cleans_up_db`). "Responds to touch" is a quality in itself, and heat is what takes
it away.

### 5. Technique, not appliance

Cooking is a short list of techniques, each doing one thing to flavour, whatever the appliance:

| Technique | What it does to flavour | What does it to sound |
|---|---|---|
| Heat (searing, roasting) | Transforms: new flavour that was not in the produce | Drive and amp gain: new harmonics |
| Reduce | Concentrates: the same, denser | Compression: the quiet parts brought up |
| Strain, sieve | Removes: what is left is clearer | EQ, filters, and the cab, which is above all a filter |
| Emulsify | Holds two that would not mix together | A parallel blend; it breaks when the two are out of phase (`polarity.json`) |
| Rest, infuse | Time lets it open and spread | Reverb and delay |
| The vessel | Imparts its own character to everything cooked in it | The cab and its microphone: every other part is heard through it |

One block can do several (an amp heats and strains). Seen this way, the chain is a *method*, read in order:
"heat with a Plexi pushed by a Klon, strain through a 4x12, rest in a plate."

### 6. Taste as you go

Cooks season in pinches and taste after each one; they never add the whole amount at once. The loop of
seasoning (a small turn) and tasting (the phrase once, through the dish) is the kitchen's main gesture, and it
can be made one gesture: a turn is tasted at once.

### 7. Fair tasting

Palates tire, and a bigger portion always seems better: louder always sounds better, and ears adapt to what
they have just heard. Fair tasting means the same portion (level matching, which the app does), no labels (blind
comparison, which it has) and a cleansed palate between tastes (a moment of silence, or the dry phrase).

### 8. A meal is a progression

Courses are not kinds of ingredient; they are the stages of a meal, each set against the one before: something
light, something rich, something sharp to finish. In playing, the courses are the parts of a song (verse,
chorus, solo) and the menu is a preset's scenes. The app has both (songs with parts, scenes on a chain). This,
not the block categories, is where *courses* belong, and contrast between them is a quality of the whole menu.

### 9. Pairing

A dish is chosen with what is drunk with it, and a dish that is perfect alone can drown a wine. A tone sits with
a band and a song: Band fit, and the level of the song being played along with, are pairing. "Great alone" and
"right in the mix" are different judgements and should be asked separately.

### 10. Recipes are ratios and methods

A good recipe scales with the produce: ratios, and methods that say what to look for ("cook until it smells
nutty") rather than amounts alone. A tone recipe should say what to listen for: "gain to just past the
point where it breaks up when you dig in", "bass lower than feels right alone". The cookbook's recipes and the
gear table's starts are amounts; the kitchen's recipes should be method first, with amounts as a starting point.

### 11. The taster's vocabulary

Wine and coffee have flavour wheels: words arranged from general to particular, so that a taster finds the word
for what they taste. Players' words (`lab/sound/words.py`) are such a vocabulary, with remedies attached. Laid
out by quality, they let the player say what they taste by pointing.

### 12. Tasting notes are measurements

A sommelier's notes describe what is perceived. The kitchen's notes come from measurements, named for what
they measure, with any inference marked as one ("harmonics 9 dB when played firmly; suggests crunch").

### 13. The line: watching the sound cook

A chef stands in the kitchen while the food moves through it: prepped, seared, rested, plated, carried to the
pass. At each station the chef can look at it, taste it, and stop the line. Food is slow enough to watch;
sound goes through the chain in a millisecond. In slow motion, the chain *is* a line: the note comes in raw from
the guitar, and leaves each station changed.

This is not only a picture. The app listens to any chain silently, from the computer through the unit and back
(`lab.hearing.listen`), and keeps what comes back. A chain cut after a station is the dish as it leaves that
station, so walking the line is one listening per station: the note, its harmonics and its tail as they are
after the drive, after the amp, after the cab, after the reverb. What a station did is the difference between
what came in and what went out, measured.

It gives the player what the finished dish cannot:

- **Where a taste comes from.** Sent back as fizzy, the line shows the station where fizz enters (the drive's
  harmonics) and the one that should have strained it and did not (the cab's low-pass): the place to fix, not
  only the knob that hides it.
- **Tasting at a station.** The dish as it leaves the amp, before the cab, is harsh, as unseasoned stock is
  flat; tasting it there teaches what the cab does.
- **Slow motion.** The first bite stretched across the screen: how the drive squares the pick's edge, how the
  compressor rounds it, how the reverb spreads what is left.

The two time axes meet here: the palate is the note's own time (first bite to finish), the line is its
journey through the kitchen. The chef watches one note's palate change from station to station.

The cost is time: one listening per station, about half a minute each on the unit. The app already listens to
sounds by itself while the unit is free (`Listening.use_free_unit`); the stations are listened to the same way,
quietly, kept by the chain's digest up to each station, and again only for the stations after a change. When the
chef looks at the line, what is known is there; a station not yet listened to says so, and can be listened to at
once on request.

## Where it breaks, usefully

- **Nothing is burnt.** Cooking cannot be undone; sound can, at no cost. The kitchen should invite trying.
- **Tasting takes seconds.** A mouthful is instant; a phrase takes several seconds to hear, so every comparison
  costs time and memory. Fair tasting matters more here than in a kitchen, and a measurement that saves a
  listen is worth more.
- **No hunger.** Appetite does not change what tastes good, but fatigue and loudness do.
- **The eater is the cook.** The player tastes with their own hands in the dish: touch is part of the flavour,
  which no food has.

## What the kitchen becomes

0. **The line**, as the kitchen's centre: the chain as stations in order, the produce coming in at one end and
   the dish leaving at the pass; one note followed through it in slow motion, from what was measured at each
   station; any station stopped at and tasted. *Built on silent listening of the chain cut after each station,
   done while the unit is free.* **Built:** the line has taken the course columns' place; each station shows
   the measures as bars from the dry guitar's, with a tick where the dish came in, and the largest change it
   made; its card lists them all (`lab/desk/stations.py`, `larder.MEASURES`). Not yet: tasting the dish at a
   station, and the note drawn in slow motion.
1. **The palate**, in place of the block-category courses: the dish as a shape in time (first bite, middle,
   finish) with its measured notes under each part, and the Shape knobs that act there; beside it the balance
   of the basic qualities, as one profile against the aim. *Built on measurements the app already makes.*
2. **Taste as you go**: a turn of a knob is tasted at once (the phrase once through the dish), on request.
3. **The method**: the chain read in order as techniques (heat, strain, reduce, emulsify, rest), with the cab
   as the vessel. Ingredients, preparations and substitutes stay, reached from the method.
4. **The menu**: a song's parts as the courses of a meal, each with its scene, and the contrast between them.
5. **Fair tasting**: same portion, no labels, a cleansed palate, as one way of tasting two dishes.
6. **The taster's wheel**: the players' vocabulary by quality, to point at what is tasted.
7. **Recipes as method**: what to listen for, then the amounts to start from.

The first two change the most for the least: the palate is a new way to see what is already measured, and
tasting as you go is a new way to use what is already there.

### What the kitchen built so far says, and what it should say

| Now | Who it makes the cook | Instead |
|---|---|---|
| "What shall we cook?" | the app, with the player | "Ask the sous-chef…": the player asks for help |
| Specials, opened by themselves | the app (the chef's specials) | **Ideas**: what the sous-chef brought when asked |
| Send it back | the player as a diner | **Too …** (hot, sharp, muddy…): the cook's own judgement while tasting, with the sous-chef's remedy |
| Cook it | the app | **Prep it**: the sous-chef preps the recipe, the cook finishes it |
| Ordered as "…" | the player as a customer | **Asked for** "…" |
