# Using the Quad Cortex API in Tone Lab

Review of `9fa6b1e`, 13 December 2026. The goal is to get from a sound on the desk to a set the player can trust on stage, with less time waiting for the unit. The proposals below are in delivery order. The [discovery results](QC_API_DISCOVERY.md) and [wire specification](QC_WIRE_SPEC.md) track which USB operations have actually worked.

## Delivery order

| Order | What the player gains | First useful change | What would prove it works |
|---|---|---|---|
| 1 | Shape, Difference and saved presets agree | Keep the original routes when measuring. Distinguish grids that the desk cannot fully represent. | Two parallel inputs survive a neutral Shape check. No verification succeeds for the wrong grid. |
| 2 | Organize a set quickly and resume an interrupted save | Plan the set locally, verify the saved songs, write only what changed. Keep the current guarded save path. | A second save writes nothing. Replacing a preset under the same name stops reuse. Every destination reopens in order. |
| 3 | Hear level changes and check all scenes sooner | Prepare one sound once, measure each of its scenes, then move to the next sound. | Eight separate readings with one warm recall where safe. Peaks, intended boosts, mutes and tails agree with independent renders. |
| 4 | Know before rehearsal which songs need attention | Check assets, routing and the current QC settings against the last successful run. | Each missing asset points to a song, scene and block. A changed cab bypass identifies the affected rows. Unknowns stay visible. |
| 5 | Turn one good sound into a whole song | Make an editable variation on B, copy a part, change only what was requested and compare. | Verse stays intact when Solo changes. Scene names, switching, expression, levels and the audible change are checked after reopening. |
| 6 | Go back to the sound from last rehearsal | Compare a readback with the last verified version and audition the older one on B. | The previous version survives an edit. Restoring a supported sound to a new slot leaves the current one intact. |
| 7 | Reuse the player's best work across sounds | Index known presets by content, reuse a block or a row, and validate new designs on a second phrase. | Find every known use of an IR, transplant a block without changing its neighbours, and show which measured qualities carried over. |

**Start offline** by fixing the two-row measurement and previewing a set without writing it. **On hardware**, first verify that a generated grid survives saving and sounds like the ordinary build. This matters for every eligible new design. Then check how the QC copies an existing playable preset into an empty slot.

## What the code does today

[Playing first](PLAYING_FIRST.md) and the [playback review](PLAYBACK_REVIEW.md) already cover quick changes in place, paired A/B, background preparation, levels and partial saves. Keep those paths. A ready song, a measured sound and a verified saved preset answer three different questions.

| Evidence | What we can use | Limit |
|---|---|---|
| [Cortex Control 4.1.0](QC_WIRE_SPEC.md#compiled-sender-behavior-in-cortex-control-410) | 72 command families in the extracted schema. 163 editor senders mapped across 41 families. | A sender tells us what the editor can construct. Device acceptance, units and persistence need separate evidence. |
| [Two editor recordings](QC_WIRE_SPEC.md#coverage-and-collecting-a-single-batch) | 42 families observed. 28 also have a mapped sender, 14 appear only in the recordings, 13 only in the sender map and 17 in neither. | These are family counts. Observing `File.READ` gives no evidence for `File.COPY`. |
| [Working grid on CorOS 4.1.1](QC_WIRE_SPEC.md#generating-a-preset-from-a-design) | Three 10–14 block builds took 11.15–13.80 s incrementally and 1.63–1.74 s with known layouts. `RecallPreset.UPDATE` replaced the working grid and left it unsaved. | Disconnected bench grids. Time to first playable note, audible equivalence and persistence of a generated grid are still open. |
| [Existing saves](../lab/qc/unit.py#L275) | `Unit.store` writes the working preset, recalls the slot and compares name and represented values. The editor's two ordinary saves also used the working grid. | The mapped `preset_payload` senders target plug-in presets. A backup restore is a separate operation. |

### Repeat the baseline offline

Run [the workflow check](../tests/qc_workflows.py) in the project root. It prints observations, so a fix can change the numbers. It uses the simulated unit, synthetic phrases and temporary data. It opens no editor or visible window.

```powershell
.\.venv\Scripts\python.exe tests\qc_workflows.py
```

| Scenario at the reviewed commit | Directory reads | Recalls | Preset writes | Block additions |
|---|---:|---:|---:|---:|
| Save three two-block songs from an empty cache | 10 | 6 | 3 | 6 |
| Save the same three after measuring each once, excluding preparation | 7 | 6 | 3 | 0 |
| Swap songs 2 and 3 after the warm save | 5 | 4 | 2 | 0 |
| Repeat a completed set | 1 | 0 | 0 | 0 |
| Repeat after replacing the first preset under the same name | 1 | 0 | 0 | 0 |
| Measure eight scenes of one cached sound | 0 | 8 | 0 | 0 |
| Check neutral Shape immediately after listening to a two-row sound | 2 | 3 | 1 | 4 |

The table counts simulator calls. USB packet counts and elapsed times still need measurement. The two identical retry rows expose a problem. Both reported three saved songs, including the run with a different first preset. The eight-scene run returned eight readings from eight replays. Keep those replays when reducing recalls.

The directory count has a concrete cause. One read checks space for the set. Each new save checks the next free slot and checks again after preparation. A cold build also checks the build slot. First try sharing the initial directory between adjacent planning and slot checks with no intervening device work. Retain the final check after preparation.

## Correctness findings

### 1. A Shape check can drop an entire signal path

[`Engine.hear_shaped`](../lab/qc/engine.py#L638) takes actual values from [`Rig.ready`](../lab/qc/rig.py#L47). That copy has every inlet disconnected. It passes the copy through [`listen`](../lab/hearing/listen.py#L112), which prepares it again. With no inlet left, [`routed`](../lab/sound/chain.py#L648) feeds only the first populated row. On identical parallel rows 1 and 3, row 3 went from `(12, 14)` to `(0, 14)`. The same phrase measured **6.021 dB lower** with empty knobs. [Shape verification](../lab/desk/listening.py#L497) can therefore attribute a routing change to a knob.

Use [`render`](../lab/tools/common.py#L46) as the pattern. Prepare once, apply knobs to the actual values, retain the requested chain for routing and select the intended scene. Share preparation with listening while keeping its softer replay, test signals, decay checks and latency retry. Test two external rows, an internal row link, a mute and a nonzero scene. Neutral Shape must match the plain reading and avoid a second cache entry. Compare a real knob change with an independently rendered copy.

### 2. A saved name can hide a changed song

[`Setlists.confirmed` and `save_set`](../lab/desk/setlists.py#L401) compare a local sound ID, knob positions, chain key and numbered name. On retry the live check sees the folder, slot and name. The reproducer replaces a two-block preset with a single different amp at that address. The retry accepts the old receipt. The simulator even derives the file key from the name. A key or date alone needs evidence before it can stand for contents.

Record the actual playable result after readback. Keep the original requested sound separately so that a sparse design can still match its expanded defaults. Old receipts remain readable and need verification before reuse. A mismatch stops that plan and leaves the occupied slot untouched.

### 3. A desk sound can stand for two native grids

[`from_preset`](../lab/sound/chain.py#L365) reads `splitter`. Cortex Control's [splitter senders](../lab/qc/senders_4_1_0.tsv#L28) write `combined_splitter`. Two synthetic 4.1 grids differing only in that field passed [`native.complete`](../lab/qc/native.py#L28) and produced the same [slot key](../lab/sound/chain.py#L305) and [snapshot revision](../lab/qc/discovery.py#L178). `native.keep` protected the first file by declining the second. Looking up the second key still returned the first grid. Which field controls the audio on a real split remains open.

Keep a fingerprint of the retained native fields separately from the editable chain. Bind reuse to the actual source, including firmware, and decline ambiguous matches across native storage and the QC cache. Compare raw source, intended grid and independent readback. Identify the active splitter with a labeled edit before extending the model. Preserve previously kept files. Keep tempo, MIDI and file identity out of ordinary sound imports as [the native loader](../lab/qc/native.py) intends.

### 4. Two scene cases need explicit coverage

- [`plan_values`](../lab/sound/chain.py#L482) emits one mixer write containing an eight-value tuple. [`Unit.execute`](../lab/qc/unit.py#L326) passes it to a scalar API. The simulator raised `TypeError` when only scene B changed from 0.40 to 0.55. The pinned SDK also calls `float(value)`. Follow the [output fader planner](../lab/sound/chain.py#L539) for assignment, scalar changes and the resting scene. Prove mixer and splitter addressing separately. Refuse unsupported cases before starting a build.
- [`scenes_in_use`](../lab/sound/chain.py#L244) checks numeric block variations. An unlabelled synthetic stock cab with two IR keys across A and B returned zero, so [Match levels](../lab/desk/setlists.py#L319) would check A alone. Compare typed values with `same` and cover mixed selectors and labels. The fixture tests the software model. Device support for switching an IR by scene remains unknown.

## Fast organization

Start with the existing [set rows](../lab/desk/setlist_view.py), [Sounds search](../lab/desk/search.py) and **Save the set to QC**. Let the player arrange songs offline. Show the intended bank and switch, what needs saving and any conflict in the song's row. Keep the explanation behind the existing hint. No hardware changes while dragging.

1. **Read the directory once per planning pass.** [Slots](../lab/qc/slots.py#L71) already shares its opening preset listing with [the library](../lab/qc/library.py#L99). Derive the preset and [asset](../lab/qc/assets.py#L103) views from the same complete result where possible. Keep folder and file keys, slot, flags, date, firmware and read time privately. `library.entries` currently keeps the name and address. The SDK derives the read slot from array order. Validate the destination index independently for a copy. A missing entry is unknown.
2. **Plan before borrowing the unit.** Freeze song order, numbers, names, chosen sounds, Shape and levels. Compute the intended playable routes and available slots below the cache. Mark songs without a sound. If a change would force later songs out of order, show the affected suffix and space needed before writing. A change to the order, the unit or the source invalidates the plan.
3. **Verify only what the plan relies on.** A directory can answer where a file is. To prove what is in it, use a verified content revision or an independent readback during an explicit, safe handoff. If reading would disturb playback or recall an unknown preset with possible MIDI effects, leave it unverified. Never scan the library by recalling every preset.
4. **Execute and reconcile.** Recheck the current selection, unsaved state, source and free destination before acting. [`Engine.save`](../lab/qc/engine.py#L673) already refreshes the target after a long build. Keep that protection. Record each intended operation locally before submission and replace it with a receipt after verification. On timeout, disconnect or restart, check what actually landed before issuing another write. Stop on uncertainty. Keep earlier receipts and give back the player's selection.

| Decision per song | Requirements | Action |
|---|---|---|
| Keep | Verified playable content, intended name and position in order | Reuse the saved slot. |
| Save | New sound, edited Shape, changed trim, different routing or new numbered name | Use the existing guarded save to a free slot. Prefer the verified presented sound or cache, then a supported native or generated grid, then ordinary edits. |
| Copy, after proof | A saved, playable source already matches the complete intended performance and required name | Use one verified `File.COPY` to a known empty destination and reopen it. Check that the source is unchanged. |
| Block | Conflicting contents, incomplete listing, unsupported controls, unresolved asset, uncertain write or insufficient room | Show which song needs attention and why. Leave the existing files alone. |

**Why copy is a narrow optimization.** [Cache slots](../lab/qc/rig.py#L29) have their inputs disconnected. Copying one directly can produce a silent song. Reordering also changes the `01 …` names that [`preset_name`](../lab/desk/setlists.py#L397) generates. In the repeatable swap above, the resulting set used **slots 1, 4, 5**. Slots 2 and 3 still held the old order.

**Plan for the footswitches.** Show the actual [bank and switch](../lab/qc/library.py#L86) sequence. For that swap, keeping song 1 gives 1A → 1D → 1E. A fresh run at 1D → 1E → 1F costs one extra save but removes the jump over the old versions. Offer the contiguous run when the player wants to step through the set and space permits. Preview both costs locally. Leave the previous versions in place. Defer in-place moves, renames, swaps and deletion until their collision and recovery behaviour is known.

Measure time from Save to the **last verified receipt**, including directory reads, checks, reopens and recovery. Compare cold, warm, unchanged, one edited song, reorder and interrupted retry for 3 and 24 songs. Track median and slowest runs, directory reads, writes and changed slots. The first target is zero duplicate or misplaced writes. Time saved by skipping verification does not count.

## Beyond organization

### Hear the whole set sooner

[`measure_set`](../lab/tools/levels.py#L200) renders each (sound, scene) separately. Group consecutive targets by exact sound, knobs, route and measurement context. Hold the prepared sound on the unit, switch scenes and replay the same phrase. Keep the first scene as the level reference, every scene's peak and the second pass over changed copies. Check cancellation, player selection and decay between replays. Fall back to independent recalls for long tails or scene-dependent behaviour that fails comparison. Measure both setup overhead and audio time.

For audition speed, record which path [`Engine.present`](../lab/qc/engine.py#L167) took and why [assembly](../lab/qc/assemble.py#L19) declined a design. Learn missing row layouts during ordinary builds or existing idle work. Retain only defaults from freshly added blocks. Compare request to first playable note, including routing and levels. Preserve the player's ability to interrupt background work.

### Explain why a familiar sound changed

Use [`read_settings`](../lab/qc/discovery.py#L136) in **Setup and sound check**. Compare the relevant rows of cab and IR bypass, I/O routing, Global EQ, tempo and scene bypass behaviour with the last accepted setup. [Observed settings](QC_WIRE_SPEC.md#verified-settings-and-performance-control) include separate row masks for cabs and IRs. A bypass change on row 3 should identify songs that use a cab there. Report the actual change, leave its audible impact as a hypothesis and offer a fresh listen. Avoid changing global settings automatically.

[Listening](../lab/desk/listening.py#L95) and [set matching](../lab/desk/setlists.py#L269) already identify the phrase and sound. Include relevant firmware, calibration and proven signal-path settings in measurement validity. Test one setting at a time with a fixed phrase. Invalidate only affected results. A screen-brightness change should cost zero replays. Treat stale or missing settings as unknown.

### Build a playable song from a favourite part

Create an editable B from A. Copy Verse to an unused scene, raise Solo's output within measured headroom, change a delay or bypass state, then compare on the same phrase. Show the intended changes and flag unrelated ones. Check the untouched scenes, footswitches, expression ranges, names, mutes and routing. Preserve the original sound and use existing Undo. Start with local edits for represented controls.

[`SceneCopy.copyScene`](QC_WIRE_SPEC.md#compiled-sender-behavior-in-cortex-control-410) constructs `UPDATE` with two indices and `is_swap`. Before using it on a working grid, determine which values, labels, colours, tempo and assignments follow a copy. Use a disposable scene with distinct values in each field and compare all eight scenes. Keep unsupported fields visible during import or revision.

### Recover a previous version without restoring a backup

On explicit import and verified save, retain a private, immutable copy of the source bytes when available, alongside the editable sound, firmware, dependencies and receipt. In History, compare two versions with [the existing diff](../lab/qc/discovery.py#L207) as a starting point. Translate coordinates to musical changes such as “Solo gained 2 dB” or “the second cab mic now uses a different IR”. Show omitted and unrecognized fields separately.

Put the older supported sound on B and save to a fresh slot only on request. Keep file metadata, MIDI messages and tempo out of the audition. A local source copy still needs its external assets. Whole backup containers remain outside the [single-preset importer](../README.md#bring-a-single-preset-into-history).

### Make the library useful by sound and by dependency

- Index [imported presets](../lab/qc/discovery.py#L81) and already read grids locally. Extend search to find an amp, scene or asset key. Show which songs depend on a particular IR or capture and which have never been inspected. A shared name cannot establish a match. Use [asset references](../lab/qc/assets.py#L209) to cover both cab mics, stereo loaders and capture versions. Report unavailable plug-ins and unresolved versions separately.
- Let the player reuse a known block with its values or an intact row on B. Check the destination's available processing, expression and stomp conflicts first. [Model presets and favourites](QC_WIRE_SPEC.md#session-preset-state-and-inventory) can rank familiar choices after verifying their identifiers. Keep local reuse independent of device-side editing.
- For [designs](../lab/sound/design.py) and [Shape](../lab/sound/knobs.py), state what should change and what should stay. Test the proposed change on a second phrase or pickup, match level for blind A/B and keep the simpler sound when both work. For [IR experiments](TRANSFORMATIONS.md#an-experiment-you-can-hear), compare offline convolution with a QC replay of the same signal after verifying file format, length and asset identity. A short IR captures the linear part of the experiment.

## Hardware checks in order

Use a dedicated, authorized bench session. Record versions and the starting slot and scene. Keep monitoring muted, use disposable Tone Lab content, respect unsaved edits and confirm restoration. Capture one labelled editor action at a time, then close the editor for independent Tone Lab checks. Save raw recordings, exports, keys and names only in the data folder or ignored `personal/`.

| Check | Evidence needed to enable the next step |
|---|---|
| 1. Generated grid → save → reopen | Take the same supported design through both builders. Check the working grid, store to fresh empty slots, recall away and back, compare routes, all scene values, assignments and the replay of a fixed phrase. Account explicitly for file metadata. |
| 2. Existing playable preset → empty slot | Observe the editor copying a disposable source to a known nonzero empty slot. Compare source key, destination index, resulting name, full directory delta and reopened contents. Repeat with a second destination. Simulate a blocked destination, lost reply and partial result before considering multiple files. |
| 3. Split → edit one scene → reopen | Vary one mixer control and one splitter control separately. Compare the sparse messages, active field, scene mode, all stored values and audio. Then try scene copy. |
| 4. Editor or front panel → desk | Edit a parameter in the same slot twice while already dirty. Test a scene change, a manual recall and a reconnect. Require a fresh baseline after a gap and reject stale plans. |

[`Host`](../lab/qc/host.py) owns the session. [`Unit`](../lab/qc/unit.py) remains the only write boundary. Set levels before connecting inputs, enforce the ceiling and protect the player's current selection. `Unit.guard` checks position. It cannot detect edits within one slot. Recheck relevant contents before applying a plan. Keep [shared observation passive](QC_API_DISCOVERY.md#evidence) and editing exclusive. Keep [MCP](../lab/qc/mcp.py) read-only until the same checks work through the host. A future client should submit a bounded operation such as saving a verified copy.

For each promoted operation record command **and action**, versions, prerequisites, values and units, expected replies, readback, persistence, interruption behaviour, measured cost and a synthetic regression case. Distinguish decoded, seen in the editor, captured, repeated on hardware and shipped. Recheck affected operations after updates. Keep whole-device restore, firmware, licensing and account work in the official editor.

### Related references

- The [Quad Cortex manual](https://neuraldsp.com/manual/quad-cortex) and [USB audio guide](https://neuraldsp.com/getting-started/using-quad-cortex-as-an-audio-interface) cover performance controls, file workflows and audio routing. Track MIDI, USB audio and editor messages separately.
- Compare the pinned [qc-mcp adapter](https://github.com/lexasoft123/qc-mcp), its [Windows results](https://github.com/lexasoft123/qc-mcp/blob/main/docs/WINDOWS.md) and the [independent Cortex client](https://github.com/pacharanero/cortex) when investigating gaps. Check licensing before incorporating code or data.
- [Trace recording](../lab/qc/trace.py) and [simulator contract checks](../tests/test_lab_sim_contract.py) cover Tone Lab device calls and exported presets. [Editor captures](QC_WIRE_SPEC.md#coverage-and-collecting-a-single-batch) provide a separate view of messages in both directions.
