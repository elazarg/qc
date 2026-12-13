# Tone Lab for Quad Cortex

Tone Lab helps you make and improve presets for a Neural DSP Quad Cortex by playing and talking: two sounds side by side, your guitar or a recorded phrase through either, and one line to ask in. Designs come from an assistant that knows the unit's models and how players set them; the app builds them on the unit, listens to them silently, and puts them in front of you.

Start it with **Tone Lab.exe**, **Start Tone Lab.cmd**, or `.\.venv\Scripts\python.exe -m lab`. `python -m lab --simulated` runs it with a simulated unit and no hardware. Opening it again brings the open window forward.

[What should change when I play?](docs/TRANSFORMATIONS.md) describes the direction for future versions. Start with the guitar as played, say what to change and preserve, then find the closest way to do it on the available gear.

## The desk

Everything happens in the one window: no other windows, no dialogs, no keyboard shortcuts. A list that drops down and the words of a **?** are drawn inside the window. (One exception: if the app cannot start, a message box says why, because there is no window yet to say it in.)

**The top row** is there on every screen. At its left, the instrument you are playing: a tile with its picture and name. Click it and choose another from the list beneath; the whole app follows at once (the Guitar and Phrase panels, what the designer is told, gestures, and the phrase, when one was recorded on that instrument). Left of it, the learning symbol, the kitchen symbol (a pot) **A B**, which switches between playing and comparing, and the list symbol, which opens a **setlist** in A's place: songs in order (adding one asks for its ideas in the background, each the whole song in one preset with its parts, such as Verse, Chorus and Solo, as scenes), each with the sound you chose for it (✓), built into the unit's cache while the guitar rests so that going from song to song is a recall (its dot is full once ready), dragged into order and saved to the Tone Lab setlist in that order with **Save the set to QC**; **Match levels** first brings every song to one loudness, measured silently through the unit and set in each song's own level, the tone left alone. Playing is where the desk rests: one sound, the one chosen, on the unit, put there the quickest way (a change written in place while the guitar plays on, a recall from the app's 32 cache slots, or a build played at once and stored into the cache later). Comparing puts A and B side by side on one preset, so switching between them is instant; Copy, blind comparison and the difference are there. Nothing borrows the unit while you play: listening, checking turned knobs and storing into the cache wait for 45 s of quiet strings (10 s with the guitar paused), or happen when you ask (docs/PLAYING_FIRST.md).

**Search** opens from the magnifying glass. Find a preset by name, setlist or slot. For History and local preset versions you can also search for a model, scene name, IR or capture key. The search uses the local index and marks uninspected directory entries. Choose a result to put it on B while keeping A.

**Learning the guitar** is a screen of its own: the learning symbol puts it in the place of everything below the top row, and brings the desk back as it was when pressed again. It has two views. The **Guitar Learner** (for a guitar it has a photograph of: the Charvel) records or opens a dry clip, shows what it makes of it, and tags it with the controls set on the photograph. **Teach a control** (any instrument) teaches two settings of one control, checks a fresh take, and maps a return gesture to a Shape knob.

**The kitchen** is the same work in the words of cooking, on a light screen of its own in the same place: the pot in the top row puts it there and brings the desk back. The sound on A or B is a dish on one of two plates; its blocks are ingredients on **the line**, stations in the chain's order from the guitar on. Each station shows what was measured of the dish as it leaves it (harmonics, highs, lows, compression, what rings after the note, as bars from where the dry guitar has them) and the largest change it made: so you see where a taste comes from. The app listens along the line silently while the unit is free and the kitchen is on show, and again only from a change on; a station not listened to yet has empty bars, and its card has Listen now. Six or seven of the Shape knobs are its tastes (Heat, Zest, Grain, Bite, Richness, Aroma, Sweetness); under them, **Too** hot, sharp, muddy, thin, wet… says what you taste too much of as the remark for you, and saying it again tries the next remedy, as on the desk. Click a station for its card: what it models, the dish as it leaves it, ways players prepare it and the unit's named settings, leaving it out, and substitutes (the same kind of model, those the cookbook says go with the rest of the dish first; like-named controls are carried across). Otherwise the card has three pages: **Ideas** (the round's three designs, what the sous-chef brought for what you asked; they open when they arrive, a click puts one on B, and three more are a click away), the **Cookbook** (your recipes, the sounds you kept, then documented sounds with what goes into them and **Prep it**, which asks for one) and **This dish**: the dish written as a recipe, its method in the chain's order with the amounts stated and the tastes it was seasoned to, with the heart that keeps it among your recipes. You are the chef; the kitchen is a sous-chef that helps quietly or when asked. The line at the bottom asks it for something, and takes what the desk's ask line takes. Everything done there is on the desk too, with Undo; the kitchen opens again at the next start until you go back to the desk.

The desk shows what is done with a thing, not a paragraph about it: what is worth knowing once is behind a **?** beside it, shown while the pointer rests there, or after a click until the next. A symbol says its name while the pointer rests on it, and a control that cannot act now is dimmed and says why. The line under the tiles says what just happened, and clears once anything else happens.

- **A** and **B** are two sounds; click one to hear it. Each tile shows the sound's chain as a row of block symbols, each naming itself on hover (those that differ from the other side in its colour) and three scales, distortion, brightness and tail, with a ring where the round aimed and a dot where listening placed the sound. B's tile also says which Shape knobs stand elsewhere than A's.
- The guitar plays through the selected sound whenever A or B is ready, and comes back by itself after the app has used the unit; the speaker mutes it and brings it back. ▶ plays the phrase once through the selected sound and ⟳ repeats it; pressed again, either stops and the guitar is heard again. Switching between A and B moves only the input. While the guitar plays, the app watches its dry input and listens to sounds silently only once the strings have been quiet for a few seconds; a note played meanwhile ends the listen. Beside them, the phrase is drawn as a strip: its shape, the part that loops and, while it plays, where it is. A click opens the Phrase panel. ● records a take at once (with the pickup setting last chosen in the Phrase panel, if one was) and, pressed again, stops it and keeps it; while it records, the dot is lit red and the strip fills as the take grows (45 s at the most).
- Between the tiles: the arrow copies B to A, the eye compares blind (it hides the names and may swap A and B; pressing it again, or marking one, says which was which and puts them back), and Undo, which says what it would take back.
- Drag onto a tile: the other tile (a copy), a design of the round, a sound from History, an IR. The buttons in the panels do the same.
- **Ask** in the line at the bottom. A remark in players' words (“a bit tighter”, “muddy when I palm mute”, “fizzy”) moves the Shape knobs at once, with the remedy players usually try first that this chain can perform; the next remedy is offered as a link, and when the last one has been tried the line says so and nothing is sent to the assistant for it. A request that reads as a change to the selected sound (“more sustain from the fuzz, without more mud”, “make it heavier”) revises a copy of it and keeps everything the request does not change. Anything else (a sound, an artist, a song, “make …”) starts a round. The exact name of one of your presets brings it in. While a request is out, the line above the ask line names it and counts the seconds, with **Cancel**. The **?** in the ask line lists what else it takes.
- **Songs** need no naming: when a request is for a song (“Comfortably Numb, the second solo”), the assistant says which song and part, the round shows it, and a sound you keep or save from it becomes that part of the song. History lists the songs and their parts.
- **Rounds.** A round is an aim (how distorted, how bright, how much tail) and three designs that reach it by different routes; the first goes on B and the chips step between them (a click, or the mouse wheel over them), each with a pip for whether it has been listened to. Once all three designs of a round you asked for have been listened to, three more are prepared in the background from what was heard and what you marked, said and played; **› next three** brings them, **‹** goes back.
- **Listening.** While nothing plays and the unit has been left alone for two seconds, the app listens, silently, to what is on show and has not been heard as it is set now: the sounds on A and B first, then each design of the round. Pressing Guitar or Phrase stops a listen at once. A sound that could not be listened to says so on its tile, and is not tried again until it, the phrase or the scene changes.
- The heart (keep) and the cross (not this) at each tile's corner are your marks; they go into the next round and teach what you prefer. The app's own tags (the aim, what it heard) are kept apart.
- **Scenes.** Choose a part under the tiles to hear it on both sides. **Edit scene** lets you copy it to an unused scene, name it, adjust its level in dB or switch individual blocks. **Apply to B** makes a variation you can undo. To keep Verse and make a louder Solo, start on Verse and tick **Copy to scene** before changing its name and level. Raising a level requires measured headroom. Apply block changes first and measure again before adding a boost.
- **Save to QC** asks for the name in place and writes the selected sound, with its knob positions, to the next free slot of the **Tone Lab** setlist.
- Reopening the app comes back to where it was left: A and B, the round, the scene, the phrase and its loop, and the open panel. A session that cannot be put back is set aside as `session.set-aside.json` in the data folder, and the desk opens empty and says so.

Panels open beside the tiles. The top row names four, each with its symbol: **Shape**, **Sounds** (with History as its first tab), **Guitar** and **More**. The others open where their subject is: **Chain** from a tile's blocks, **Phrase** from the phrase strip or the pickup dots beside the instrument's name, **Difference** from the two squares between the tiles.

- **Shape**, **Chain** and **Sounds** act on the selected sound and say which side that is. **Shape**: the pad (with **Tone field ›** beside it for more), the knobs this chain can move, each with a mark where it rests and its position, and hearing it without the knobs. After a turn the app listens and says whether the knob did what it says, with what it measured.
- **Chain** shows each block's named settings, measurements, harmonics, frequency response, **In words** and the Nano Cortex sheet. With A selected, **Reuse on B** can append a block to a serial row or copy an independently routed serial row to an empty one. Scene values follow the scene letters. Hover over an unavailable destination to see why.
- **Difference → Measure A and B now** replays the phrase silently through both sounds. Bars show the differences in four measures and eight frequency bands with the level difference removed. When another take is available for this instrument, **Check another take** adds dots for that recording. Your selected loop stays in place.
- **Phrase**: the takes recorded, each with its setting, length and what was played (the ✕ puts one away, into `phrases put away` in the data folder); recording a new one with its pickup setting and, to compare settings, what was played; and the loop's edges to drag.
- **Sounds** lets you find presets by name or slot. **Work on this** puts one on A and an editable copy on B. **More with this preset** keeps it as a Tone search reference in the chosen scene or leaves it selected on the unit. A supported copy retains scene assignments, expression ranges and stomp assignments. Some split and scene controls need the original grid or Cortex Control. Sounds with performance assignments use independent audition slots. **Put in A's (or B's) cab** uses your IR on both stock cab slots or both sides of a stereo loader, with the sound's name and cab filters preserved. Captures can replace the selected sound's amp alone or its amp and cab.
- **History**, the first tab of Sounds: songs, what your choices say, and every sound, under the request it came from, newest first, with your marks; type to narrow it.
- **Guitar**: **Gestures on**, which listens for 20 s, and 20 s more after each gesture, and shows the seconds left; what each pickup setting of your instrument puts out, drawn as a bar to the peak of its held notes against where the humbucker most presets assume peaks (in sentences behind **In words**, which compare settings only on takes marked as the same gesture). Takes are recorded in the Phrase panel and with the red ● beside ⟳.
- **More**: the side tools, each shown in the panel's place with **‹ Back**: **Levels**, **Tone search**, **Tone field**, **Comparison workbench**, **Versions and the unit**, **Setup and sound check**, **Usage and feedback**, **POD Go presets**, **Songs you listen to**; and measuring the USB round trip.

New tone requests have access to a compact catalog of eligible Quad Cortex blocks, local IRs and captures with known versions. The designer gets detailed starting points for familiar gear and can choose other entries or use rows 2 and 3. It can look up gear for requests where a source could change the sound, such as a specific song. You can ask it to research further in the same request box.

Rounds can compare a focused chain with a studio version that uses a second voice or parallel effects. Requests for width and depth get a layered starting point when the grid has room. **Shape → Add parallel space** adds filtered stereo echoes and plate behind the selected sound. Shape can then move both echo times and feedback amounts. Requesting a saved preset by name in a new design can share its grid structure, model names and scene bypass states with the designer.

**Levels → Match a song’s parts** measures the chosen scenes of the song's parts and verifies the proposed trims with the same phrase before keeping matched copies. Add a target offset to a part name, such as `Solo +2 dB`, to keep an intentional level difference. **Setup and sound check** reports input headroom, a suggested input-gain cut if needed, USB output peaks and mono compatibility. The guitar and phrase audition controls still work before measurements are ready.

New designs show suggested pickup, wiring and knob positions for the selected Charvel or Les Paul. When installed, the ML Sound Lab IR is the default for new electric sounds that need a cab. A recording still uses the settings it was played on.

For play-along volume (the **Volume** part of Levels), set the Windows default output to Quad Cortex Out 1/2, play a typical section at your usual app level, and choose **Levels → Measure music**. **Spotify Normal** supplies a −14 LUFS starting target. The reference and guitar offset survive a restart. With a reference, the unmeasured audition starts at the preset's native level. Tone Lab measures a short reamp when idle, then matches both original and new sounds to the target with clean gain, within measured headroom. **Save to QC** applies a measured trim to a copy in the Tone Lab setlist. Re-measure if you change app or Windows playback level. The shared Quad Cortex master knob sets monitor volume. Only the music's loudness and endpoint name are stored locally. For an input-gain check use **Sound Check → Check: play now** and play your hardest.

**Setup and sound check → The Quad Cortex → Check the Quad Cortex** checks the current set against the QC's settings and available IRs and captures. Use **Keep this setup** when the rig is right. The next check shows changes alongside affected songs, scenes and blocks where known. The check leaves the QC settings alone. A change to stage I/O or Global EQ is a reason to listen again. Its effect on USB replay is unverified.

**More → Tone search** compares the first scene of each candidate with the reference. A reference taken from A uses the current scene. For a note-by-note comparison, keep the same phrase and loop edges. Moving the loop, changing Shape or changing a relevant measured condition can require a fresh replay.

**More → Versions and the unit → Local preset versions** compares a previous read, import or confirmed save with the selected sound. Choose a supported version and **Put on B** to audition a copy. **Save to QC** gives it a new slot. Referenced assets still need to be available.

**Guitar Learner → Idle reference** keeps one muted-string recording per guitar configuration, including pickup, wiring and knob positions. Tone Lab can also use a stable gap in an exactly labeled dry take. **Setup and sound check → Noise while idle** reuses that dry audio through the selected preset and compares it with a silent input. It offers a preset copy with a gate when it measures a quieter idle and the soft replay still comes through. Re-record a reference if the input gain or the noise in the setup changes.

A file (a WAV, a POD Go backup, a Spotify export) is chosen in place: from the list of those found where such files are kept (the data folder's `imports`, Downloads, Music, POD Go Edit's Backups), or by pasting its path and pressing Enter; a path that cannot be used says why.

While the learning screen records or listens it has the audio input: Guitar and Phrase say so instead of starting. Beside gesture listening the guitar still plays, and Phrase stops the listening first. While the Levels tool's offset or mute is on, a line under A and B says so, with **Back to the desk's own level**.

A fault is said on the line and written with its trace to `errors.log` in the data folder; stopping, cancelling and a unit busy with your own edits are said and not logged.

## What the app does on the unit

The app holds the unit for the whole session in a process of its own and gives your preset back when it closes, or when it next starts after a crash. Sounds are built once and kept in the **Tone Lab** setlist, slots 222 to 253, named `TL …`; after that they are recalled in half a second. A and B sit on one preset (rows 1–2 and 3–4) when they fit; a larger preset is compared by recalling it. Nothing is connected until its level is set, and nothing plays louder than 6 dB above unity. Saves go to the lowest free slot of the **Tone Lab** setlist below the cache. My Presets 255, “Tone Lab Preview”, is the build slot.

The app never recalls over a preset with unsaved edits: it waits, and says so, until you save or discard them on the unit. A preset you choose by hand on the unit is left alone: the app listens to nothing and sends no sound until you click A or B. Before every write it asks the unit which preset is selected; `python -m lab time-switch` times what that costs when switching between A and B.

Only models found to work on this unit are offered: plugins you do not own (Gojira, Soldano, Petrucci, Rabea, Misha, Tim Henson and others) are refused or pass the guitar through untouched, and are left out. The processing each model needs, and the unit's named settings, were read from this unit (CorOS 4.1.1); after a firmware update, `python -m lab budget` and `python -m lab named-settings` read them again.

### Arrange and save a set

1. Drag songs into order and choose a sound for each. The bank and switch preview uses the last available directory. Arranging the set makes no preset writes.
2. Choose **In order** to keep as many saved songs at the start as possible, allowing gaps. **Consecutive** finds adjoining switches, which can require more new copies. Hover to compare the estimated number of writes. Existing presets stay in place.
3. **Match levels** uses each song's first part and checks peaks in every scene. Match again if the phrase or sounds change. Eligible scenes share a single recall and each gets a separate replay.
4. **Save the set to QC** checks the available slots again and saves the chosen sounds with their levels and Shape positions. **Verify and save** recalls existing presets to confirm their contents and reconcile an interrupted save. **Mute monitoring and disconnect MIDI gear first.** A recalled preset can send MIDI. A matching name alone is insufficient. If a song has changed on the unit, review the warning or choose fresh consecutive slots to keep both versions.

## Your data

The data folder also holds private preset sources and their descriptions under `preset-versions`. Imports keep the original bytes. Reads and confirmed saves keep a serialized copy of the QC's reply. A repeat read of identical content at the same address on the same firmware reuses the copy. This archive can contain names, MIDI and other information excluded from the playable sound. Keep it private.

Sounds, rounds, songs, phrases, the Guitar Learner's recordings and labels (`learner`), the assistant's ledger, the unit's directory and its named settings (`device-presets.json`), and the start-up log live in `%LOCALAPPDATA%\Tone Lab` (`TONE_LAB_HOME` overrides it). The first start checks what the app needs, once (`python -m lab doctor` repeats the checks), and brings in the history an earlier version of the app left in `tone_sessions` in the program folder; `python -m lab migrate` does that again and adds only what is new. The Guitar Learner's data and the named settings kept there are copied to the data folder the first time they are needed; the originals are left as they were.

## The assistant

Designs and revisions are made by the Codex CLI (`codex login` once). Every call is written to `ledger.jsonl` with its kind, who asked (you, or the app preparing three more), its length and outcome, and no more than 80 calls are made in a day by your clock, yours and the app's together. A round takes about a minute; listening to its three designs about another minute and a quarter.

## Command line

```powershell
$lab = '.\.venv\Scripts\python.exe'
& $lab -m lab doctor            # what the app needs, and whether it is there
& $lab -m lab migrate --dry-run # what would be brought in from an earlier version's history
& $lab -m lab directory         # the presets on the unit
& $lab -m lab time-switch       # how long switching between A and B takes on the unit
& $lab -m lab pod "$env:USERPROFILE\Documents\Line 6\POD Go\Backups\<backup>.pgb"
& $lab -m lab history .\StreamingHistory_music_0.json   # songs by how often you chose them
& $lab -m lab shortcut          # build Tone Lab.exe and the Windows shortcut
```

`python -m lab --help` lists the rest. Every command that uses the unit takes `--simulated`.

`.\.venv\Scripts\python.exe -m lab qc-api --help` lists the API discovery commands. [Build a searchable USB reference](docs/QC_WIRE_SPEC.md#machine-readable-schema-and-traces) from Cortex Control and optionally compare it with saved captures. See [Quad Cortex API discovery](docs/QC_API_DISCOVERY.md) for hardware results, offline tools, and MCP setup. The [QC workflow review](docs/QC_API_PLAN.md) includes repeatable simulator checks, the cost of verifying saved songs and the remaining hardware questions.

### Bring a single preset into History

For a preset already on the unit, choose **Sounds → Work on this**. Tone Lab keeps the original on A and puts an editable copy on B. On CorOS 4.1.1 the desk can reuse the native grid over USB when it needs to build the same sound.

For a trusted individual CorOS 4.1 `BinaryPreset` protobuf, open **Sounds → Presets → Import .pb**, select the file and choose **Keep in History**. This reads the file locally without changing the selected preset. The same import is available from the repository root.

```powershell
.\.venv\Scripts\python.exe -m lab qc-api preset-file "C:\path\to\sound.pb" --schema 4.1 --keep
```

This works offline. Open **History** to try the new sound, then use **Save to QC** to put it in a free slot. Omit `--keep` to inspect only. Add `--simulated` for the simulated desk's History. Keep exported presets and command output private.

When `native_grid_kept` is true, Tone Lab saved a native grid in its private `grids` folder. Preset identity, MIDI messages and tempo stay out of the imported sound. Referenced IRs and captures must already be on the unit. The source file remains unchanged. Whole backups use a different format.

### Faster builds for new designs

On CorOS 4.1.1 Tone Lab can assemble a new sound locally and send the working grid in one USB update. This happens automatically in **Tone Lab Preview**. The desk still prefers a verified on-unit cache hit or a matching native grid.

The first time it sees a supported row, Tone Lab lets the unit place the blocks, then remembers their original defaults and processor assignment in the private `block-defaults` folder. New designs can reuse those rows with different controls, scenes, bypass states and primary footswitch assignments. A new block order needs a new placement. Split paths, plug-ins, external assets and other unsupported designs use the ordinary builder.

Tone Lab disconnects the inputs before the update and reads the whole preset back before routing or saving. **Save to QC** writes a named preset to a free slot. See the [USB findings](docs/QC_WIRE_SPEC.md#generating-a-preset-from-a-design) for measured times and limits.

## Installation

Windows, Python 3.13, the Quad Cortex's ASIO driver (installed with Cortex Control), Git, and the Codex CLI for the assistant.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m lab shortcut
```

The tests use a simulated unit and a temporary data folder; they cannot reach the unit, the audio driver, the assistant or your data. Close Cortex Control and any audio program holding the driver before starting the app. The earlier app, `tone_lab/`, was removed on 2026-11-22; the tag `with-tone_lab` is the last commit that has it. See [what Tone Lab knows about tone](docs/TONE_KNOWLEDGE.md), [what tone research says](docs/TONE_RESEARCH.md), [the Guitar Learner's design](docs/GUITAR_LEARNER_DESIGN.md), and the reviews of the code ([the desk and the unit layer](docs/CODEBASE_REVIEW.md), [everything else](docs/WHOLE_CODEBASE_REVIEW.md)). [AGENTS.md](AGENTS.md) holds the rules for working on it.

## Personal data

This repository is public and holds only generic code and knowledge. Everything about a particular player stays on their computer: recordings, sounds, rounds, the assistant's ledger, the guitar profile, the taste model and the listening-history analysis live in `%LOCALAPPDATA%\Tone Lab` (its `personal` folder for analyses), and documents about one player's unit, usage or gear go in `personal/` at the top of the project, which git ignores. Account exports (`my_spotify_data*.zip`, streaming-history files) are ignored too. Tests use made-up data.

Tone requests send the request text, instrument and pickup setting, guitar profile summaries, and the names of eligible local IRs and captures with temporary design IDs. Direct requests can include the measured peak of the current dry phrase. Revisions and follow-up rounds can include the chain, earlier candidate summaries, measurements, and your remarks. A new round you request can include the ten guitar-led artists from your listening analysis. Background rounds omit the listening history and phrase peak. **Ask about the artists** separately sends the artist and title summary shown in that tool. Recordings, capture file keys, raw account exports, and the taste model stay on the computer.
