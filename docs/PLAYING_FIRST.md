# Playing first

The player works with the guitar in hand. He wants to hear, play and try things quickly: the first sound fast,
every switch and every small change without a wait, and nothing taking the unit away while he plays. This page
says what was wrong, what the app does instead, and what follows from the same complaints.

## What he said (2026-12-01)

- Working on a preset takes long; so does every switch and every small change. The unit has 32 cache slots, yet
  each preset seems to be loaded slowly every time.
- It plays for a moment while it prepares, then works on the other preset, then there is silence (or a level so
  low he cannot tell).
- The first result should be fast; the rest can be prepared in the background.
- Listening and fine-tuning only when the guitar has been idle for a while, or when he asks.
- Comparing A and B is a mode of its own. Playing and experimenting (asking for songs) is another. Preparing
  whole setlists is a third, not yet touched.

## Why it was slow

1. **The cache held pairs.** A and B were put on one preset (A on rows 1–2, B on rows 3–4) and the 32 cache
   slots were keyed by the pair. Any change to either sound, or a new B beside the same A, was a new pair: the
   playing stopped (`Engine.show` began with `quiet`), and the pair was built from nothing (11–17 s) and stored.
2. **Background work began after 3 s of quiet strings.** A pause between phrases was enough for the app to
   borrow the unit and listen to a sound (about half a minute each, three passes), then to the round's other
   designs; a knob turned was checked by listening 4 s after the turn. Each listen takes the sound off the
   guitar: the silence.

## What it does instead

**Play is the resting mode.** One sound is on the unit: the one chosen. `Engine.present` puts it there the
quickest way there is:

| The sound | What happens | Time |
|---|---|---|
| a change to the sound on the unit (a value, a block left out, a substitute, the volume, Undo) | the difference is written in place, the guitar still connected where nothing structural changed | a fraction of a second |
| another sound already in the cache (the other side, another design, History) | its slot is recalled | 1–3 s |
| another sound not in the cache | built on the build slot and played from there, not stored first | 8–15 s |

Switching to another sound is never written in place: the sound being left is stored into a cache slot first if
it is not there yet (a second or two), so that every sound played this session is a recall away. Only a change
to the sound playing, or going back from one, is written in place (`present(revision=True)`; the studio knows it
from the sounds' parentage).

A change is written in place exactly: the app keeps, for every sound it has had on the unit this session, the
preset as the unit held it with every value stated, so going back (Undo, or the sound before) writes those
values and not whatever the slot holds now. A sound that was never on the unit is written in place only when it
states every value the sound on the unit states, so nothing is left over from it.

A sound played but not yet in the cache is stored into a cache slot later, while the guitar is idle, so that
coming back to it is a recall.

**Compare is a mode of its own.** Only there are A and B put on one preset side by side, so that switching
between them is instant; both tiles, Copy, blind comparison and the difference live there. In Play the desk
shows one tile, the sound chosen.

**The guitar comes first.** Nothing borrows the unit while the guitar is played: listening by itself, the
check of turned knobs, the line, storing into the cache, all wait until the strings have been quiet for
`LIVE_IDLE_SECONDS` (45 s), or until nothing has been played for a while with the guitar paused. Asked for (the
Measure symbol, Listen now on the line), they happen at once. A note played during any of them ends it and the
guitar is heard again.

## Volume (2026-12-01)

The player asked for a volume that is the right combination of parameters, not a master volume. Each tile has
one: a speaker and a track, the sound's own level from −24 to +12 dB, saved with it (`Studio.volume`,
`levels.with_volume`). It moves the faders of the rows that leave the preset together, so a parallel blend stays
as it is, up to the unit's ceiling; louder than that it continues on a clean Gain block at the end of each of
those rows. Quieter takes back such a trim first. It never touches the amp's master or drive (they change the
tone), and it is not the desk's listening level (the Levels tool), which is how loud the desk plays everything.
A turn is a change to the sound playing, so it is written in place.

## What follows from the same complaints (not all built yet)

- **The first idea of a round plays as soon as it is built**; the other two are built into the cache while the
  guitar is idle, so stepping to them is a recall. (Built: the first through `present`; the rest when idle, by
  listening, which caches what it builds.)
- **Levels that jump.** A sound nobody has measured plays at the preview level (−12 dB); after it is measured it
  is matched. In Play there is nothing to match against but the music reference, so a jump after the first
  listen should be avoided: match to the reference or keep the preview level until the player asks. *Not yet.*
- **Words that flash.** "Getting A and B ready…" on every change; a change written in place says nothing.
  *Built for Play.*
- **Prefetching.** While idle, the sounds likely next (the round's designs, the sounds either side in History,
  the next songs of a setlist) are built into the cache, newest first, never more than the 32 slots. *Partly:
  the round's designs, through listening.*
- **Saving to the unit** should be the same in place write and a store, not a rebuild. *Not yet.*
- **Setlists.** A setlist is a list of songs, each a preset with its scenes (verse, chorus, solo), saved into a
  setlist on the unit in order. Preparing one is batch work the app can do while the player is away: designs
  for every song, levels matched across the set, each saved, with a checklist of what is done and what waits for
  his ear. Switching songs while practising the set is a recall from the cache. *Built, first part (below).*

## Setlists (2026-12-01, first part)

A mode of its own, behind the list symbol in the top row (`lab/desk/setlists.py`, `setlist_view.py`). The set
takes tile A's place; the sound for the song picked is on the tile beside it, played as in Play.

- **Adding a song asks for it**: its three ideas are asked for in the background, one song at a time, and wait in
  the set; nothing takes over the tile. The call is the player's (he asked by adding it).
- **Each line shows where the song is**: ideas on their way (◌), ideas to choose from (○), a sound chosen (●),
  saved on the unit (● green), asking failed (!, click to ask again). Named on hover.
- **Picking a song** puts its chosen sound on the tile, or else its ideas (the round, with its chips). ✓ on the
  picked line makes the sound on show the song's.
- **Order**: a line dragged up or down moves the song; × takes it out. Several sets, each named (the name is
  typed in place), chips to switch, + for a new one.
- **Save the set to QC** saves each song's sound into the Tone Lab setlist in the set's order, named with its
  place ("03 Little Wing"); songs without a sound are passed over and counted.

- **Match levels** brings every song to one loudness. Each song's chosen sound, its Shape knobs applied, is
  played silently through the unit and measured (integrated loudness, true peak); one loudness is planned: the
  music reference's when one is set, otherwise the quietest song's, never past a true peak of −3 dBTP. Each trim
  is written into the song's sound as the volume is written (the output faders, then a clean trim at the end;
  never the amp), as a new version that becomes the song's. The button is dimmed while the songs are the ones
  matched last (its hover says at what loudness); a song whose sound changes since makes it active again.

- **Scenes per song.** A song of a set is one preset, its parts switched with the unit's scene footswitches. Its
  ideas are asked for that way (designer.md, "stage"): each design is the whole song, its guitar parts named as
  scenes in the order they come (two to four, such as Verse, Chorus, Solo), a lead lifted in clean level after the
  amp. The song's line names its parts after its sound's name. Saved, the preset opens on its first part (a build
  ends on scene A). Match levels measures each song in its first part and moves every scene of it together, so
  a solo keeps its lift over the verse.

- **The set readied in the cache.** While the set is open, one sound is played and the guitar rests (the same wait
  as listening), the songs' chosen sounds are built into the unit's cache one at a time, in the order the set
  will reach them from the song picked (`Listening.ready_set`, `Engine.cache`), at most 24 of the 32 slots. Each
  build is silent and the sound being played is recalled after it, Shape knobs as they were; the guitar coming
  back stops a build, and it is tried again at the next rest. Going from song to song is then a recall. A song's
  dot is full once its sound is ready, dimmed until then (named on hover).

Not yet: a song deliberately louder or quieter than the rest (a solo spot); a slot range of its own on the unit for each set; practising
through the set without the computer.
- **Practising with the set.** Moving from song to song (and scene to scene) with the guitar in hand, without
  touching the computer: the unit's own footswitches, the cache, nothing borrowed meanwhile. *Later.*
