# Using the Quad Cortex API in Tone Lab

This is the implementation record for the 13 December 2026 [review](https://github.com/elazarg/qc/blob/0de5763/docs/QC_API_PLAN.md) of `9fa6b1e`. The seven workflows below now have implementations and simulator coverage. The [hardware checks](#hardware-checks-in-order) are still open. The [discovery results](QC_API_DISCOVERY.md) and [wire specification](QC_WIRE_SPEC.md) distinguish editor behaviour from operations confirmed on the unit.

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

The [desk guide](../README.md#arrange-and-save-a-set) describes how to use these features. For the next bench session, verify that a generated grid survives saving and sounds like the ordinary build. Then check how the QC copies an existing playable preset into an empty slot.

## Evidence available to the app

[Playing first](PLAYING_FIRST.md) and the [playback review](PLAYBACK_REVIEW.md) already cover quick changes in place, paired A/B, background preparation, levels and partial saves. Keep those paths. A ready song, a measured sound and a verified saved preset answer three different questions.

| Evidence | What we can use | Limit |
|---|---|---|
| [Cortex Control 4.1.0](QC_WIRE_SPEC.md#compiled-sender-behavior-in-cortex-control-410) | 72 command families in the extracted schema. 163 editor senders mapped across 41 families. | A sender tells us what the editor can construct. Device acceptance, units and persistence need separate evidence. |
| [Two editor recordings](QC_WIRE_SPEC.md#coverage-and-collecting-a-single-batch) | 42 families observed. 28 also have a mapped sender, 14 appear only in the recordings, 13 only in the sender map and 17 in neither. | These are family counts. Observing `File.READ` gives no evidence for `File.COPY`. |
| [Working grid on CorOS 4.1.1](QC_WIRE_SPEC.md#generating-a-preset-from-a-design) | Three 10–14 block builds took 11.15–13.80 s incrementally and 1.63–1.74 s with known layouts. `RecallPreset.UPDATE` replaced the working grid and left it unsaved. | Disconnected bench grids. Time to first playable note, audible equivalence and persistence of a generated grid are still open. |
| [Existing saves](../lab/qc/unit.py) | `Unit.store` writes the working preset, recalls the slot and compares the name, represented values and retained grid. The editor's two ordinary saves also used the working grid. | The mapped `preset_payload` senders target plug-in presets. A backup restore is a separate operation. |

### Repeat the checks offline

Run [the workflow check](../tests/qc_workflows.py) in the project root. It prints observations, so a fix can change the numbers. It uses the simulated unit, synthetic phrases and temporary data. It opens no editor or visible window.

```powershell
.\.venv\Scripts\python.exe tests\qc_workflows.py
```

The script runs three trials by default. It reports medians, slowest elapsed times and changed positions as well as call counts. The following counts include returning to the starting preset. A warm run excludes the preceding preparation. Each cell gives **directory reads / recalls / preset writes**.

| Simulator scenario | 3 songs | 24 songs |
|---|---:|---:|
| First save, cold | 7 / 7 / 3 | 49 / 49 / 24 |
| First save, warm | 4 / 7 / 3 | 25 / 49 / 24 |
| Verify unchanged set | 1 / 4 / 0 | 1 / 25 / 0 |
| First song replaced under the same name | 1 / 2 / 0 | 1 / 2 / 0 |
| Last song edited, warm | 2 / 6 / 1 | 2 / 27 / 1 |
| Last two songs swapped, in order, warm | 3 / 7 / 2 | 3 / 28 / 2 |
| Same swap with a fresh consecutive run, warm | 4 / 7 / 3 | 25 / 49 / 24 |
| Retry after losing a save reply | 1 / 4 / 0 | 1 / 25 / 0 |

On the original three-song run the cold and warm directory counts were **10 and 7**. Both first saves took six recalls. A repeat took no recalls and silently accepted a different sound under the same name. Verification now costs a recall per reused preset plus the return when needed. The simulator counts are useful for tracking extra work. Measure real USB latency and time to the last verified save on hardware before making speed claims.

## Fast organization

The [set view](../lab/desk/setlist_view.py) and [set controller](../lab/desk/setlists.py) preview bank and switch positions using the last complete listing. Dragging does no device work. **In order** keeps a matching prefix and allows gaps. **Consecutive** looks for adjoining switches. With three songs originally at 1A, 1B and 1C, swapping the last two may cost two new presets at 1D and 1E. Three new copies at 1D through 1F let the player step through the whole set without a jump. Old copies stay where they were.

During Save the controller freezes the chosen sounds, order, numbered names, levels and Shape positions. A complete [directory read](../lab/qc/library.py) supplies both the preset list and the IR and capture cache. File keys, flags, versions and dates stay in the private directory record. The [planner](../lab/qc/set_save.py) refreshes the directory, checks the input and verifies the presets it would reuse. The final destination check follows preparation. [Unit](../lab/qc/unit.py) protects selection, applies levels before connecting and verifies the stored sound by recall. The receipt keeps the requested sound separately from a digest of the actual playable readback and firmware. A sparse design can expand to device defaults. A matching name, date or file key alone cannot prove the contents.

**Verify and save** can interrupt playback and send MIDI from a recalled preset. Mute monitoring and disconnect MIDI gear first. An unverified legacy receipt, changed preset or incompatible firmware can block reuse. The player can choose fresh consecutive slots after a conflict. A private `set-save.json` records an intended write and its expected contents before the file command. A retry reconciles a lost reply with the occupied slot before continuing. If that slot has unexpected contents, the retry stops. [Tests](../tests/test_lab_setlists.py) cover interrupted saves, replacement under the same name, preview costs and selection restoration.

A future `File.COPY` optimization requires a matching **playable** source and name. [Cache slots](../lab/qc/rig.py) have disconnected inputs. Copying one can produce a silent song. Reordering changes numbered names. Moves, swaps, deletion, direct copies and renames remain outside the planner.

## Sound and measurement checks

| Reproducer | Current result | Main checks |
|---|---|---|
| Neutral Shape on identical parallel rows 1 and 3 | Previously −6.021 dB. Now 0.000 dB change with both inputs preserved, one warm recall and zero writes. [Replay](../lab/hearing/listen.py) applies Shape to actual controls and routes from the requested chain. | [Engine](../tests/test_lab_engine.py) |
| Eight scenes on one cached sound | Eight separate replays and readings, one eligible recall instead of eight. Stateful effects, controls and audible decay can require independent recalls. | [Levels](../tests/test_lab_tools_levels.py) |
| Two exports differing only in `combined_splitter` | Distinct [source keys](../lab/sound/grid.py), stored grids, cache entries, snapshot revisions and listening identities. Cache readback also checks the actual retained grid and firmware. | [Native storage](../tests/test_lab_native.py) |
| Two unlabelled scene IR keys and a mixer tuple | Both scenes detected. The planner emits scalar writes. Untested scene changes to mixer, splitter and typed selectors are refused on hardware. | [Chain](../tests/test_lab_sound_chain.py) and [scene editor](../tests/test_lab_studio.py) |

The optional private `TONE_LAB_TRACE` records build paths, reasons for falling back to ordinary placement and audition timings. `ready_seconds` spans the host request through engine readiness. `engine_seconds` covers the engine work. Neither measures the first audible note. [Replay](../tests/test_lab_sim_contract.py) ignores these diagnostic events and still accepts older traces.

Tone search compares each candidate's scene A with the reference. It applies the requested knobs to the QC's actual defaults. The search cache also checks routes, native identity, loop boundaries, relevant setup values and the measured USB offset. A reference captured from A uses the chosen scene. Only the same loop qualifies for note-by-note comparison. See [Tone search tests](../tests/test_lab_tools_search.py).

## What else the API knowledge enables

- **Rehearsal.** The [read-only check](../lab/qc/rehearsal.py) compares the current set with the available assets and the last explicitly accepted setup. It locates cab and IR bypass changes by row and reports dependencies by song, scene and block. Missing values stay unknown. Firmware, calibration and relevant observed controls participate in measurement validity. Stage I/O and Global EQ changes are reported separately. Their USB replay effects still need measurement. See [sound check tests](../tests/test_lab_tools_soundcheck.py).
- **Scene variations.** Edit a part on B, copy to the next unused scene, change its name, switch blocks or trim the output with Undo. Boosts require measured headroom. The simulator checks save, reopen and replay including an intentional 1.5 dB lift. A direct `SceneCopy.UPDATE` still needs evidence about labels, colours, tempo and assignments.
- **Local versions.** [Version storage](../lab/qc/versions.py) keeps exact imported bytes or a serialized device read, alongside firmware, dependencies, source location and known omissions. A changed sound leaves its predecessor available. Compare represented changes in playing units, audition a supported version on B and save separately to an empty slot. [Tests](../tests/test_lab_versions.py) check damaged files, missing dependencies and readback. [Import](../README.md#bring-a-single-preset-into-history) does not unpack whole backups.
- **Search and reuse.** Search known versions and History by model, scene, IR or capture. Uninspected entries remain visible without recalling the library. [Reuse on B](../lab/sound/reuse.py) checks processing, assignments, routing and dependencies for a block or self-contained row. The [Difference panel](../lab/desk/window.py) can replay A and B on another take from the same instrument while preserving the current loop. The dots show what changed on that take. They do not establish a general property of either sound.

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
