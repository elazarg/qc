# Tone Lab review, 13 December 2026

Reviewed commit `0a6507e`. This is a review of playing, comparing, shaping and preparing a set. The findings below describe the code at that commit. The follow-up records the changes and what remains open.

**First protect the player's selection and the first note of a new sound.** Then make the desk, the measurements and the saved preset agree on exactly which sound is playing. That also addresses wasted builds, misleading comparisons and much of the work behind a slow setlist.

| Order | What the player should be able to trust | Evidence from the review |
|---|---|---|
| 1 | Selecting a preset on the unit ends background work | A cache job displaced a manual selection. Closing discarded the dirty state of a player preset in the cache range. |
| 2 | The first note has the new sound's level and scene | A new sound started with the previous +6 dB adjustment, then went to 0 dB. A scene mute disappeared. |
| 3 | Measurements describe the sound being played | Two sounds 6 dB apart shared one reading. Difference measured the first scene while Solo was selected. |
| 4 | Match and Save refer to the right songs | Moving a song during matching assigned the wrong sound. A set still 8 dB apart was marked matched. |
| 5 | The desk responds to the latest choice | Three rapid choices built all three. A full redraw of 24 songs took 220 ms. Two row actions disappeared with Shape open. |

These are simulator and hidden-window results. They establish command order, data errors and layout behaviour. They cannot establish how long a level change is audible, how the hardware responds to a recall, or how a real amp sounds.

## Follow-up on the review

The findings below record the initial state at `0a6507e`. The following results come from rerunning the same scenarios after the changes, with simulated devices, generated phrases and hidden Tk windows.

| Scenario | Observed after the changes |
|---|---|
| Player chooses another preset or plays a note | A pending build stops. A selection made during a build survives cleanup. A note during the build brings back the playing sound. Dirty presets in cache positions require evidence of ownership. |
| First connected level | The new sound starts at 0 dB once, after a +6 dB audition. Scene faders and mutes survive playback. |
| Two versions 6 dB apart | The second needs its own reading. Measured loudness and peak both rise by 6.00 dB. Play sends only B's level and records no comparison against A. |
| Difference on Solo | The reported 3.14 dB change in loudness spread agrees with an independent render of Solo. |
| Blind comparison | Both random orders use the prepared pair. Both issued `play` and `watch` in the live-guitar test. Leaving through Play or Set restores the original sides with the chosen sound selected. |
| Stereo distortion | Moving the driven channel from −0.18 to +0.17 dB relative to the clean channel changed the combined result from −16.99 to −16.81 dB. A missing fundamental suppresses tone inference while retaining the phrase readings. |
| Set levels | A reorder invalidates the in-flight plan. The first part sets loudness and each scene contributes its peak. Copies that changed are rendered again before assigning any song. A new phrase invalidates the match. |
| Prepare and save | Songs can be prepared without a phrase. A retry checks the confirmed prefix against the directory and continues at the next song. A matching, already presented two-block sound took two directory reads, no block additions, one save and one verification recall. |
| Three rapid choices | One build for the last pending choice. An intervening save keeps its place in the queue. An operation already underway can finish. |
| Redraw one of 48 songs | Median 17.6 ms, down from 390.3 ms for the previous full redraw. Unchanged paint took 9.8 ms. Both paths made 19 store reads, the same as an empty set. The 24-song case took 17.5 ms for one changed row. |

The desk keeps the row actions in view and stacks the buttons when narrow. The gallery now includes the set with Shape open. A correction to an isolated Shape move gets one follow-up measurement. The desk skips automatic correction for ambiguous simultaneous changes and indirect measures.

The follow-up run covered 1,242 tests in 174 seconds. Two opt-in hardware contract checks were skipped. All remaining tests passed, including the previously expected failure for preset contents arriving one read after the position. The gallery generated 90 images of 45 screens at the two supported sizes.

### Limits and follow-up work

- [Direct USB transfer](QC_WIRE_SPEC.md#generating-a-preset-from-a-design) replaced silent working grids on CorOS 4.1.1, including new designs assembled from previously learned rows. The desk can use this path on a cache miss and saves through the existing verified workflow. End-to-end latency, the sound of real models and live interruption timing still need measurement.
- A receipt confirms the last verified write. Retry checks the destination and name. The [QC workflow check](QC_API_PLAN.md#repeat-the-baseline-offline) reproduced a missed change when a preset was replaced in the same slot under the same name.
- The desk retains the current listen and its Shape check. A longer history by scene and calibration, a direct sustain test, and validating proposed changes on held-out takes are still open. [What should change when I play?](TRANSFORMATIONS.md) describes the research direction.
- Follow-up rounds keep the whole-song request, scene, knobs and applicable evidence. A single sound for an entire song remains valid. Proving whether proposed song parts sound distinct needs measurements.

## 1. Keep the player in control

### A cache job can take the unit back after a manual selection

[Listening.ready_set](../lab/desk/listening.py#L245) queues a build. In [Engine.cache](../lab/qc/engine.py#L247), losing the presented slot sets `presented` to `None`, but the build still goes ahead. The check for unsaved edits permits leaving a clean preset. By the time the desk checks again it sees the app's own slot.

In `EngineCase`, present a sound, play guitar with string watching on, call `device.player_selects` on another clean preset, then run the queued cache operation for a different chain. I got `True`, the unit was on a TL cache slot and `watch()` returned `moved=False`. In a separate run, with the simulated strings sounding when the cache command ran, the build still completed. The build checks the host's stop flag between writes, but the string watch only updates the time of the last note. The short [audition reading](../lab/tools/levels.py#L200) also lacks the dry-input interruption used by [Engine.hear](../lab/qc/engine.py#L576).

Check the expected slot and live string activity in the engine immediately before background work borrows the unit. Cancel on a new note between writes. Restore the previous sound only while the unit is still on the expected working slot. Exercise a player selection before the build, during it and during restoration. Check the device log for any subsequent recall as well as writes. Keep the per-write checks in [Unit.run](../lab/qc/unit.py#L229).

### A slot number can override evidence that a preset belongs to the player

[Slots.scratch](../lab/qc/slots.py#L189) checks the build slot's contents, but treats every position 222–253 in Tone Lab as scratch. Both `may_leave` and `give_back` bypass the dirty check there. I put a normally named preset at position 222, selected it, set the simulator's dirty flag and closed the engine. The previous preset was recalled and the dirty flag cleared. This requires a player preset in the reserved range.

Require positive evidence of ownership before bypassing the dirty check, including for crash recovery. Reuse a fresh directory read, the exact expected cache name and the slot record. When ownership is uncertain, leave the selection alone. Write the borrowed-preset marker and cache index using the existing whole-file helper. Both currently write directly to their destination.

## 2. Make a sound change one operation

[Engine.present](../lab/qc/engine.py#L213) resumes playback using the side's existing level. Only after it returns does [Studio._present](../lab/desk/studio.py#L736) call `play`, which requests new levels and later sends Shape positions. With the built-in music reference, a measured V30 with a −6 dB end trim, then an unmeasured Hiwatt and V30 on B, I recorded the new chain's row level after each `_play`. It went **+6, 0, 0 dB**. The final reading alone would pass. The row ceiling still held.

Send the chain, effective scene, Shape positions, intended level and peak limit together. Resolve the new level against the new chain before connecting its input. Keep the fast in-place path for small edits. Test the first connected state, including a change during phrase playback and a failed edit. Count duplicate plays.

Scene handling also needs one rule across the stack.

- [Chain.scenes_in_use](../lab/sound/chain.py#L244) checks labels and block changes. An unlabelled row alternating 0 and +3 dB across scenes returned zero scenes. The desk hides the switches and listening treats the scenes as equivalent.
- [Engine._own_mute](../lab/qc/engine.py#L314) accepts a scalar. A row with alternating scene mutes read back as eight unmuted scenes after playback. Check the actual row values in the simulator. Its audio renderer currently reads the first mute value for every scene.
- [with_output_trim](../lab/tools/levels.py#L262) declines scene-valued faders. Asking for −8 dB on the alternating row applied 0 dB. Move all terminal rows and scenes by the same feasible amount, preserving offsets, mutes and parallel balances. Test cuts and lifts, including a full row with no space for another block.

## 3. Give measurements an exact meaning

### A 6 dB change can disappear

[Chain.digest](../lab/sound/chain.py#L277) deliberately omits routing, output controls and labels, and rounds block values. That can be useful for grouping designs. [Listening.next_to_hear](../lab/desk/listening.py#L349) also uses it to copy measurements between sounds.

I listened to a V30 on A, put the same chain with +6 dB of output gain on B and asked what still needed measuring. The answer was nothing. Both readings were −14.991 LUFS and −13.974 dBTP. Measuring B independently gave **−8.991 LUFS and −7.974 dBTP**. The copied reading understated its peak by 6 dB.

The same pair exposed a performance issue. After caching A, `Engine.cache(B)` returned true. Presenting B reported a recall, but the device log showed recall, recall, add, save, recall. [Rig.ready](../lab/qc/rig.py#L46) correctly caught the mismatch and rebuilt. The reported operation and readiness dot concealed the work.

Use distinct keys for distinct questions.

| Question | What must agree |
|---|---|
| Is this a similar design? | The existing design fingerprint can remain useful. |
| Can this slot be recalled as prepared? | The stored silent preset, including output controls, internal routes, assignments and required scene names. Invalidate readiness on eviction or failed verification. |
| Does this measurement apply? | The effective signal path, outputs, scene, knobs, phrase boundaries, measurement method and calibration version. Keep a clean gain adjustment separate only where its effect is known. |

Keep old records readable. Mark incomplete evidence as historical and remeasure on demand. Keep the last few verified results per sound so moving between Verse and Solo need not repeatedly replace the only reading.

### Display, comparison and follow-up rounds disagree

- After changing the phrase, `Studio.evidence` returned nothing, while the [tile](../lab/desk/window.py#L707) still showed crunch, bright and dry. The [round chips](../lab/desk/window.py#L986) and [next request](../lab/desk/requests.py#L211) also read the base record directly. Use the current evidence for all three, including the measured Shape positions. Keep the aim ring and clear the measured dot when evidence expires.
- [Measure A and B now](../lab/desk/window.py#L1538) omits the scene from the result key. [field.contrast](../lab/tools/field.py#L135) renders both with no scene specified. With two identical Verse scenes and the amp bypassed only in B's Solo, the chart returned all zeros with Solo selected. Explicitly rendering Solo gave **3.14 dB difference in loudness spread**. Pass the scene through, reject a late result after a scene change and distinguish this quick comparison from a full listen.
- [Tools](../lab/tools/common.py#L85) fill unspecified controls from catalog defaults before applying Shape. [Listening and saving](../lab/qc/engine.py#L598) apply Shape to the built preset. The [chain code](../lab/sound/chain.py#L259) already documents how those defaults can differ. Resolve once from the built chain and reuse it for matching, comparison and saving. The size of this discrepancy on hardware remains unmeasured.

## 4. Make a set dependable from rehearsal through saving

### Match can replace a different song's sound

[Setlists.match_levels](../lab/desk/setlists.py#L254) captures sounds by list position. [apply_levels](../lab/desk/setlists.py#L300) writes the results back to the current occupants of those positions. The list remains editable.

Using [SetLevelsTest](../tests/test_lab_setlists.py), choose a V30 with −8 dB end gain and a plain V30. Call `match_levels()`, then `move(0, 1)` before polling the result. Both rows ended up referring to versions of Song 2. The original sound file survived, but Song 1's assignment was lost. Removing a row can also make a position invalid.

Capture stable item identities and the inputs to the measurement. Before committing any results, reconcile a pure reorder by identity, or reject the whole batch if anything has changed. Test removal, replacement, knob edits and a phrase change with the result held back. Reuse the [song-parts check and verification](../lab/tools/levels.py#L626).

### Matched and saved need evidence

Replace the second V30 in that test with the alternating 0 and +3 dB output from section 2. Without reordering, the first parts measured **−24.54 and −16.54 LUFS both before and after**. The status said the songs played at −25 LUFS and warned that the louder song could not be raised. `matched()` returned true and the button was disabled.

- Verify the proposed copies through the same phrase before making them current. Check later scenes for peak headroom while preserving any intended solo lift. Show a shortfall on the affected row. Keep retry available for skipped, failed or limited songs.
- [matched](../lab/desk/setlists.py#L248) compares sound IDs only. A different phrase still counted as matched. [status](../lab/desk/setlists.py#L132) trusts any previous save of the sound. After saving and turning Drive to 0.5, the saved knob record was empty and the row still said saved. Keep a receipt per set item with the verified sound, knobs, name, order and destination. Match validity also depends on the phrase and target.
- [Saving a set](../lab/desk/setlists.py#L346) forwards request text as a preset name. With `Artist / Title` second, the first write succeeded and the second failed name validation. Retrying after correcting the name wrote the first song again. Validate all names, sources and capacity up front. Freeze the batch and resume from confirmed writes after a failure. Report the actual count and slots. An unreadable sound currently gets skipped without being counted.

### Recover interrupted work

Reload a set containing a request without a round. [Picking it](../lab/desk/setlists.py#L179) says ideas are on their way while the queue is empty and no request is running. Offer retry on that row. Also protect the original file if parsing succeeds with the wrong structure or if moving an unreadable file fails. The [loader](../lab/desk/setlists.py#L33) can fall back to a writable empty set in both cases.

The first set request includes the whole-song instructions. In a scripted test, the accepted response had three designs with zero scenes, and **Three more** omitted the whole-song instructions. Keep the request type on the round, propagate it through [follow-ups](../lab/desk/requests.py#L211), and check scene names and audible changes in [design validation](../lab/sound/design.py#L906). Preserve usable partial work and identify missing parts.

## 5. Make the desk faster and easier to read

### Spend unit time on the latest choice

Three successive `Studio.put` calls on B before polling produced three builds with guitar mode active. [The revision check](../lab/desk/studio.py#L736) drops obsolete replies after the work. [Host.call](../lab/qc/host.py#L217) queues every request. Collapse pending presentation requests to the newest one, with cancellation between safe writes. Leave saves, recordings and restoration ordered. Confirm that an obsolete reply cannot mark a newer sound played or apply its knobs.

Saving a cached two-block sound still made four directory reads, added both blocks again and performed two stores including the cache write. [Engine.save](../lab/qc/engine.py#L625) always builds. Reuse a verified silent chain, retain the final destination check and verify the stored preset. On startup, [Studio.open](../lab/desk/studio.py#L591) queues a directory scan before the restore callback when the listing is stale. Reuse the opening directory read or defer inventory work until the first sound is ready.

[Idle work](../lab/desk/listening.py#L173) requires a phrase even for storing and preparing songs, and full listens precede set preparation. Separate work that needs a phrase from work that only needs the unit. In a set, prepare the next song before analysing unused designs. Evicting a slot must clear its ready indication. Test 33 distinct sounds and a session without a recording.

### Redraw only what changed

I timed nine direct calls to [Desk.paint](../lab/desk/window.py#L649) per condition with hidden Tk, one sound on B and a set of generated two-block sounds. A full redraw forced the set view's key to expire, as happens when a readiness dot changes. Numbers are medians on this machine, excluding Tk's subsequent event processing. Reads count calls to `Store.sound`, each of which opens and parses JSON. The operating system may serve the files from memory.

| Songs | Unchanged, reads | Unchanged, ms | Full redraw, reads | Full redraw, ms |
|---:|---:|---:|---:|---:|
| 0 | 19 | 13.8 | 19 | 15.8 |
| 24 | 43 | 19.0 | 115 | 220.3 |
| 48 | 67 | 21.2 | 211 | 390.3 |

[SetlistView.draw](../lab/desk/setlist_view.py#L81) reads the sounds to decide whether anything changed, then recreates every row and reads the same sounds for status, names and parts. Share one snapshot per redraw and update rows by item. A proposed target is **one changed row within the desk's 80 ms tick** for 48 songs, with no reads of unrelated songs. Keep the scroll position and any drag in progress.

### Reserve room for the actions

With eight named songs, four scenes, a phrase and Shape open, the selected row's check and remove controls were both unmapped at **both** supported sizes. At 980 pixels, Match levels got 39 of its requested 107 pixels. [The text takes the available space first](../lab/desk/setlist_view.py#L115). Reserve space for the actions before wrapping the title, put extra scene names on hover and stack the two bottom actions when needed. Include this combination in the gallery and assert both visibility and usable width.

[980 × 620 screenshot](ux-review/set-shape-980.png) · [1100 × 680 screenshot](ux-review/set-shape-1100.png)

## 6. Get more from playing and listening

### Keep Play independent and comparisons blind

With two measured sounds 6 dB apart, Play sent −18 dB to B because hidden A was quieter. Marking B as a keeper in Play recorded a direct A/B vote against hidden A. [Level matching](../lab/desk/studio.py#L882) and [choice recording](../lab/desk/marks.py#L40) both use the presence of two sounds. Restrict pair matching and direct votes to Compare. Keep absolute marks in Play. Track which sounds were actually auditioned.

Forcing both outcomes of [blind comparison](../lab/desk/studio.py#L1416) produced no engine calls in one case and `show`, `play`, `watch` in the other. That difference can give away the swap. Leaving via Play also left the IDs reversed. Use a temporary mapping from visible sides to the prepared pair. Keep scene labels neutral, do equivalent work on both random outcomes, and check every exit including Set, restart and marking. Preserve the chosen sound.

### Measure where the method is reliable

- [Probe analysis](../lab/hearing/probe.py#L211) chooses one channel for the entire pass. With `x = probe.test_signal(0.2)` on the left and `0.18 × tanh(12x)` on the right, moving the right channel from 0.18 dB below to 0.17 dB above the left changed reported harmonics from **−70 to −13.63 dB**. Measure per channel and combine powers for a stereo summary. Retain a side difference when it matters. Test opposite phase and a delay confined to the quieter side.
- A synthetic octave-up return with 392 Hz in place of 196 Hz gave **+131.9 dB** of harmonics relative to a nearly absent fundamental. Require adequate energy at the expected frequency before inferring distortion, pitch movement or cleanup. Return “unmeasured” when the pitch moved out of range. Keep those results out of automatic corrections.
- [Shape checks](../lab/sound/knobs.py#L627) compare all current knobs against the unshaped sound. Body and Tightness use the same low-end reading in opposite directions. Their combined change cannot identify either knob's contribution. Compare the last move against the previous measured positions, hold the rest constant and verify any automatic correction. For Sustain, measure time for a held note to fall by a stated amount above the noise floor. Compression is currently a proxy.

### A useful next step for the designer

Give the next round a concise account of the **actual audition**. Include the chosen scene, current Shape moves, measured differences from the aim and which changes the player kept. Keep measurements separate from inferred words. For a request like “less fizz, keep the pick attack”, try one small local revision of the selected sound, compare high-band energy and first rise on the same phrase, and let the player choose blind. Use the existing chips and Undo. Track how often a verified change survives a second phrase and a blind choice before using it as a preferred recipe.

## How to tell whether the changes help

Keep the existing engine process, guarded writes, hidden-window gallery and scripted assistant. Add these checks to the existing suites in the order above. Collect counts and timing locally, without recording song names, requests or audio.

| Workflow | Proposed acceptance check |
|---|---|
| Pick a song and start playing | No background recall after a manual selection. The first connected state has the intended scene, level and mutes. |
| Step through three designs quickly | Only the latest pending design is built. A verified cache hit makes zero block additions. |
| Compare and shape | The selected scene is measured. A known +6 dB output change moves loudness and peak by 6 dB within 0.1 dB on a steady, unclipped test tone. Changing the phrase clears stale dots. |
| Rehearse a set | Reordering during a match preserves all song identities. With the same phrase, each verified first part is within 1 LU of the plan and all checked scenes respect the peak ceiling. |
| Save, interrupt and resume | A failure on song two leaves one confirmed receipt. Retrying completes the remaining songs without duplicating song one. |

## Verification and boundaries

- Ran `.\.venv\Scripts\python.exe tests\in_parallel.py` on the reviewed revision. **1,215 tests ran in 144 seconds**, with two skipped, one expected failure and no unexpected failures. The [expected failure](../tests/test_lab_sim_contract.py#L732) models a position update arriving before the new preset contents. Whether that occurs on the unit is open.
- Ran `.\.venv\Scripts\python.exe tests\gallery.py gallery\review-0a6507e`. It produced 88 pictures of 44 screens. Inspected key workflows and captured the two additional layouts above with [DeskCase](../tests/support.py). The extra probes used isolated temporary data, simulated devices, generated signals and scripted assistant replies. They were review experiments, outside the counted suite.
- Hardware timing, driver behaviour, actual preset compatibility and real assistant output remain unverified. In a separately authorised hardware session, measure selection to first correct output, interruptions on a new note, actual recalls versus rebuilds, and repeatability of level and tone readings. Record median and slow-end times separately for in-place edits, recalls and builds. Keep traces private and replay them against the simulator.
