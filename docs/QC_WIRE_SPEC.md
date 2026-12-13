# Quad Cortex USB API specification

**We have the complete protobuf definitions in the two Quad Cortex files recovered from Cortex Control 4.1.0 for Windows. The behavior of the API is only partly known.** A field's wire type does not tell us the control's units, valid range, required device state, supported actions, reply sequence or persistence. A successful operation on CorOS 4.1.1 is evidence for that version and state.

## Machine-readable schema and traces

The [offline extractor](../lab/qc/descriptors.py) reads `Preset.proto` and `ProductionAutomation.proto` from a local Cortex Control executable without launching it. Both files in 4.1.0 match the pinned SDK's 4.1 descriptors byte for byte. The exported `FileDescriptorSet` has SHA-256 `eed223846169c1beb7a62b76c288d04d541fd1d5fd1853d0a2d8f68660f530c7`. These definitions cover the editor's known QC messages. Firmware may implement additional operations.

| Schema | Commands with messages | Message declarations | With fields | Fields | Enums | Enum values |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 4.1 | 72 | 171 | 151 | 848 | 33 | 248 |
| 4.0 | 70 | 164 | 144 | 799 | 31 | 238 |

The counts include the command enum, 20 message types that hold enums and three generated map entry types. Command 0 (`Undefined`) has no message. `NumberOfMessageTypes` is a count marker. The shared `MessageAction.Enum` defines nine codes. The enum alone cannot establish which codes a command accepts.

Run these commands from the project root. Choose a new or empty output folder for each export.

```powershell
$lab = '.\.venv\Scripts\python.exe'
$editor = 'C:\Program Files\Neural DSP\Cortex Control\Cortex Control.exe'
& $lab -m lab qc-api wire-spec --schema 4.1 --editor $editor --out personal\qc-reference
```

Open `index.html` locally. Search a command ID, field, type or sender method, follow type links, or inspect references to a type. The folder also contains `wire-spec.json` and `descriptors.pb`. Without `--editor` the schema comes from the pinned SDK. Without `--out` the JSON goes to standard output. Both versions are available through MCP at `qc://wire-spec/4.0` and `qc://wire-spec/4.1`.

The extractor takes command numbers from the embedded enum and compares them with the SDK. It records file hashes and offsets, field numbers, message and enum references, packing, maps, presence, proto3 optional fields and real `oneof` groups. It also collects method names preserved in Windows C++ type information for `…MessageSender` classes. It cannot find methods whose names were stripped. If the editor descriptors differ, the export labels them `editor` and declines to mix them with SDK-decoded traces. The HID framing constants come from the SDK.

### Compiled sender behavior in Cortex Control 4.1.0

Choose **Senders** in the local reference to look up a method by command, name, action or nested field. For example, `#File.copyUserFiles` opens the copy method and `#SceneCopy.copyScene` opens scene copy and swap. Use the action selector for exact matches. Each page links back to the command and the types that declare its fields. USB counts on that page cover the entire command family.

The [reviewed sender map](../lab/qc/senders_4_1_0.tsv) covers all **163 recovered method names in 41 command families**. For 153 methods the inspected code uses one action, seven have multiple actions across branches or callers, and three have no `action` field. These counts cover only the methods whose names survived in this build. Generic reads and initialization paths can bypass those methods.

The analysis used the Windows executable with SHA-256 `9be548fb6cbd2e8c80715015c2a2f0f248c9b01a7165004e2b017ffe2b14e65a`. The exporter adds `senders` only for that exact executable. A different build can use the same descriptors and method names but assemble different messages. The bundled SDK export and other builds retain the schema without these annotations.

For each method the review traced the C++ callback to its enclosing sender, checked where the action was selected and followed writes to protobuf message objects. The generated protobuf layout tables relate member offsets and optional presence bits to the fields in descriptor order. The table records the relative virtual addresses (RVAs) of the sender and writer in this executable. They identify code locations for review. Protobuf tag paths in the JSON come from the descriptors. For example, `4.7.1` follows `File.folder`, `FolderInfo.files` and `ProductData.key`. A method can take different branches, and some share helpers. The listed paths are selected fields the code can write. They are neither a required field list nor a claim of device support.

| Editor method | Action and fields selected by the editor |
| --- | --- |
| `SceneCopy.copyScene` | Command 22 uses `UPDATE` (1) for both operations. The two integer arguments go to `from_index` and `to_index` unchanged. The Boolean goes to `is_swap`. These fields use implicit defaults, so zero and false can disappear when serialized. |
| `SceneLabel.updateLabel` and `SceneColor.updateColor` | Commands 23 and 48 use `UPDATE` with an index and text or a uint32 color value, respectively. Valid ranges and the color encoding need a capture. |
| `File.copyUserFiles` | Command 4 uses `COPY` (5). Source and destination folders have keys. The source entries use `folder.files.key` (4.7.1). Destination entries can use `to_folder.files.index` (5.7.2). When indices are supplied, the loop pairs keys and indices in order up to the shorter list. The no-indices branch visits every source key. A separate selector can suppress the destination index. |
| `File.moveUserFiles` and `File.swapUserFiles` | `MOVE` (4) uses the shorter list even when the index list is empty. `SWAP` (8) supplies one source file key and one destination index, type 0 and a false source factory flag. No test established collision handling or index bounds. |
| `File.addLocalImpulseResponse` | `CREATE` (0) sets type 1 and the folder's factory flag to false. It places the local file buffer in `ir_payload` (7), plus a folder key and file name and date. The sender alone cannot establish accepted sample rates, preprocessing or length limits. |
| `File.addPluginPreset` and `File.modifyPluginPreset` | Both wrappers select `CREATE` (0). Their common builder uses type 0, a plug-in folder flag and `preset_payload` (8). The modify path also sets a file key. The ordinary `addUserFile` and `updateUserFile` paths use file metadata. |
| `DefaultParameters.getParametersMessageBuilder` | Two callers select `CREATE` (0) and `UPDATE` (1) for a row and column. The two recorded startup requests used `READ` (3), with no populated `all_defaults` in the replies. A bulk defaults export remains unverified. |
| `LocalBackup.sendBackupChunk` and `LocalBackup.install` | Both use `UPDATE` (1). The chunk writer sets `is_last_chunk` and can include `backup_json`. The install writer sets `can_apply_backup=true`. The sequence, replies and restore effects are outside this static check. |

The distinction between a numeric zero and an absent tag matters. For example, the compiled user-save sender selects `CREATE`. The two ordinary editor saves show no action tag after decoding. Similarly, the action for a scene swap is determined by its sender, despite the existence of a shared `SWAP` code. `GridMove`, `Confirmation` and `SuspendConnection` have no action field at all.

### Add observations to the reference

Use a saved Windows USBPcap recording and the QC device address from that recording. For example, with a recording in `personal\session.pcap` and address 2, run the following in the same PowerShell session.

```powershell
$tshark = 'C:\Program Files\Wireshark\tshark.exe'
& $lab -m lab qc-api wire-trace personal\session.pcap --schema 4.1 --device 2 --tshark $tshark |
    Set-Content -Encoding utf8 personal\session.jsonl
& $lab -m lab qc-api wire-spec --schema 4.1 --editor $editor --trace personal\session.jsonl --out personal\qc-observed
```

Repeat `--trace` to count additional recordings. `wire-trace` emits one JSON line per reconstructed USB message with its direction, frames, epoch time, command ID, decode status, populated fields, and action and request ID when present. `--values` adds decoded values. Keep recordings, traces and generated files in the private data folder or git-ignored `personal/`. The reference counts known fields and actions without copying values, file paths or request IDs.

The browser filters commands by observed, unseen or incomplete decoding. Each field counts once per USB message in each direction, even in a repeated list. Nested counts combine all commands. Implicit defaults may disappear in protobuf decoding. The counts exclude the synthetic key and value fields of map entries. Older traces may lack nested or unknown field checks. The JSON reports how many messages were checked.

## USB framing

The input reports observed here contain the report ID and 128 data bytes. ID 2 is host-to-device and ID 1 is device-to-host. Each payload begins with a chunk length and flags. Keep independent reassembly state per report direction. The logical message ends in an eight-byte little-endian trailer containing a 16-bit command, 32 reserved bits, and a 16-bit hash. The protobuf body can be gzip-compressed. TShark exposes the HID report data separately from the USB control setup bytes. The device report arrived on interrupt endpoint `0x81`, and editor writes used USB control endpoint `0x00`. [SDK protocol reference](https://github.com/lexasoft123/qc-mcp/blob/main/PROTOCOL.md) · [USBPcap transfer types](https://desowin.org/usbpcap/capture_limitations.html)

## Verified settings and performance control

| Editor control | Wire operation | Observed behavior |
| --- | --- | --- |
| Device Settings → Brightness → Screen | Command 9 `GeneralSettings.UPDATE`, field 4 `screen_brightness` | Display values 5 and 7 corresponded to wire values 15 and 21. This establishes three wire units per UI step between those values. Full range and rounding remain unmeasured. |
| Device Settings → Scene Bypass State Behavior | Command 9 `GeneralSettings.UPDATE`, field 9 `scene_block_bypass` | `0 ALWAYS_OVERWRITE`, `1 NONSTOMP_OVERWRITE`, `2 NEVER_OVERWRITE`. Each UI selection yielded a matching device reply. |
| Device Settings → MIDI Settings → Ignore duplicate PC | Command 9 `GeneralSettings.UPDATE`, field 12 `ignore_duplicate_pc` | Explicit Boolean `true` and `false` both echoed. This panel's change used command 9. Command 8, `MIDISettings`, was absent from the first capture and appeared when editing the preset's MIDI Out messages in the second recording. |
| Device Settings → Hold Timing | Command 9 `GeneralSettings.UPDATE`, field 39 `hold_timing` | The UI displayed a 500–1,000 ms range. The two tested settings, 700 and 800 ms, sent ordinals 2 and 3 and got matching echoes. |
| Device Settings → Dynamic Latency Compensation | Command 9 `GeneralSettings.UPDATE`, field 27 `enable_dynamic_delay_compensation` | Disabling and restoring sent explicit Booleans with matching replies. |
| Device Settings → Global Bypass | Command 9 `GeneralSettings.UPDATE`, fields 7 and 8 `global_bypass_cab` and `global_bypass_ir` | Two independent nested messages carry row Boolean flags. The cab sequence was row 2, rows 2 and 4, row 4, then an explicitly present empty message. IR row 3 was enabled and restored separately. Each update echoed the same nested value. |
| Scene strip | Command 13 `Scene.UPDATE`, field 3 `selected_scene` | B sent 1 and A sent 0. The corresponding replies echoed those values. |
| Startup settings | Command 9 `GeneralSettings.READ` | Cortex Control's initial request carried no request ID. The unit returned a full UPDATE with no request ID. In a later exclusive session an explicit request ID worked and returned the settings after restoration. |
| I/O routing and Global EQ | Commands 3 `IOSettings.READ` and 38 `GlobalEQ.READ` | Seen at startup. The replies included nested I/O settings and Global EQ parameters and bypass. Opening the settings panels alone did not establish write behavior. |
| Master level, mode and tempo | Commands 17 `MasterVolume.READ`, 14 `Mode.READ`, 33 `GlobalTempo.READ` | Seen at startup. These also work through the exclusive read interface. Global tempo continued arriving as telemetry. |
| CPU load and I/O metering | Commands 26 `CPULoad`, 5 `IOMeter`, 37 `GridModelMeter` | The editor sent subscription-shaped requests with the default action omitted and explicit DELETE messages when scope changed. CPU and I/O produced unsolicited UPDATE traffic. This explains why a generic correlated CPU READ can time out. |
| Tuner | Commands 27 `ShowTuner` and 6 `Tuner` | Open sent `ShowTuner.UPDATE` with `show=true`, then `Tuner.UPDATE` with `enable_meter=true` and a separate settings READ. The read returned source, frequency, and mute. Closing omitted `show` and explicitly disabled the meter. |
| Gig View | Command 24 `ShowGigView.UPDATE` | Opening set `show=true` and closing omitted it. Both replies matched the request ID. |

Known settings edits above used sparse UPDATE messages. In the trace, each update included its own request ID and the edited field. A brightness edit also led to extra replies for dimmed-LED mode fields carrying the same ID. Match both request ID and expected payload fields. Do not treat the first reply for that ID as a complete snapshot. Startup traffic and telemetry can carry no request ID.

Other `GeneralSettings` fields include LED brightness, MIDI channel/clock/USB, row-wise cab and IR bypass, hold timing, dynamic delay compensation, looper assignments, master volume assignment, and storage information. The schemas expose their encodings, and many appear in a full read. Keep read and write evidence separate. `qc-api settings` and MCP `get_settings` expose the full `GeneralSettings` read alongside the existing I/O, Global EQ, master volume, tempo, and mode reads.

## Settings schema changes between 4.0 and 4.1

| Wire family | Recovered descriptor difference |
| --- | --- |
| General settings | 4.1 removes the cloud endpoint at field 20 and adds external clock tempo and out-of-range fields at 40 and 41. |
| I/O | 4.1 adds a nested preset-selection field at 6. |
| Global EQ | Field 5 changes from a Boolean to a nested model-preset selector. Field 6 is present only in 4.0. Use the firmware-specific descriptor before interpreting or constructing this payload. |
| Version | 4.1 adds a cloud endpoint field at 19. |
| New command families | 4.1 adds command 71 `ModelPreset` and 72 `RemoteControl`. |

## Session, preset state and inventory

| Operation | Evidence from the startup capture |
| --- | --- |
| Establish a session | `ResetCommsBuffers` sent a request ID and session ID. The device echoed the session ID. `Connection` carried the connected flag. Regular `KeepAlive.UPDATE` carried `is_online`. |
| Read the preset pointer, contents, and edit state | The editor sent `SetlistPosition.READ`, `RecallPreset.READ`, `PresetDirty.READ`, and `Scene.READ`. Replies included the folder, slot and factory flag, the nested preset and reason, the edit-state message, and the selected scene. An empty edit-state payload apart from the action was observed for a clean preset. |
| Enumerate files | A `File.READ` carried `omit_factory_content`. `File.UPDATE` replies included a content estimate and typed folder messages. The device streamed hundreds of replies from one request. |
| Recent and favorite items | `RecentsFavorites.READ` used item type and the favorite flag to select a list. The reply included items and echoed those selectors. |
| Model catalog and model presets | `ModelRepo.READ` returned `model_repo_payload`. `ModelPreset.READ` and another request carrying a loaded model hash returned model preset entries and loaded selection metadata. |
| Editor state and gatekeeping | The editor requested looper, undo history and Gig View state during startup. The trace establishes which families answer during initialization. Their editor controls and state transitions still need individual labels. |

## Captured preset editing and persistence

The second recording used one elevated worker for the entire batch. It reconstructed 7,771 messages, including 1,032 host-to-device messages across 42 distinct command IDs. A disposable preset in an empty Tone Lab slot held the edited graph. The input was disconnected before editing, the settings were restored, and the original factory preset and scene were read back after the editor closed.

| Editor action | Request and observed behavior |
| --- | --- |
| Recall empty, saved, or factory preset | `SetlistPosition.UPDATE` carried the folder key, zero-based slot, and factory flag. |
| Disconnect input | `Grid.UPDATE` carried `preset.chains[].in_portid=0` and the row. The unit returned targeted updates and then reported the preset dirty. |
| Add amp or cab | `Grid.UPDATE` carried the model hash and zero-based column inside the targeted row. The add generated multiple messages under one request ID. |
| Assign Gain to scenes | A sparse `Grid.UPDATE` set `params[].scene_mode=true` for index 0 of the test amp. After selecting scene B, a second update sent `param_values[].float_value` of about 0.66768. The UI showed 6.7 in B and 5.0 in A, including after saving and recalling the preset. |
| Move a block | Command 12 `GridMove` carried a `move[]` record with source and destination coordinates and `is_drop=true`, plus the pre-move grid's model IDs. The unit echoed `move[]` without a request ID. |
| Create a split and mixer | Dragging a block to row 2 also used `GridMove`. The requested source and destination plus the prior grid were enough for this editor action to create the split and mixer. The later saved preset contained split controls and mixer data. [Quad Cortex manual](https://neuraldsp.com/manual/quad-cortex) |
| Change mixer level | `Grid.UPDATE` addressed `preset.chains[].mixer[].params[]`, with the row, parameter index 0, and normalized float. In this test 0.62128174 was shown as −7.7 dB for Level A. The unit echoed the same float. |
| Toggle block bypass | `Grid.UPDATE` used `preset.bypass[].colBypass[].sceneBypass[]`. The bypassed state used `bypass=true`, and re-enabling the block sent an empty scene entry. |
| Bind a local IR to a stock cab | The tested stock cab's first mic selector used a sparse string update at parameter index 1. Its value was the IR key beginning with `CIR_`, with no display name. This is a different path from the dedicated IR Loader. |
| Assign expression pedal | The Bass parameter used a sparse update with `expression=1`, `expression_min=0.0`, and `expression_max=1.0`. The pedal assignment stayed visible after recall. Physical pedal movement was outside this test. |
| Assign a stomp switch | `Grid.UPDATE` carried `preset.stomp_mode_assignments[]` with column, zero-based stomp index 3 for D, and `type=PRIMARY`. The unit echoed the update. |
| Edit preset tempo | `GlobalTempo.UPDATE` used parameter index 0. The preset-tempo UI mapped 120 BPM to 0.400 and 121 BPM to 0.405 in this test. The update carried no request ID, and the preset dirty flag tracked the change and restoration. |
| Configure preset MIDI Out | Command 8 `MIDISettings.UPDATE` carried `general_midi_messages.messages[]` with source 0 for footswitch A and a list of message slots. CC used type 1 and channel 1 as displayed. Returning to None sent empty message slots. Both changes echoed. No physical transmission or preset-load MIDI was tested. |
| Save into an empty slot and save it again | Command 4 `File` carried the destination folder and index with the default zero action omitted. The first save supplied the name. Saving the same slot again omitted it and yielded an additional device-side DELETE notification for the preceding file entry, followed by a replacement entry. Both saves returned the full recalled preset and new position with the same request ID. A later recall confirmed the stored graph and scene values. |

## Can a whole preset travel over USB?

**Yes. On CorOS 4.1.1 one `RecallPreset.UPDATE` replaced the working grid over USB.** Selecting a preset already saved on the unit uses a position update. Saving the working grid to a slot uses a separate file command.

### What the editor can construct

Offline inspection of Cortex Control 4.1.0 on Windows found the serialized 4.1 `ProductionAutomation.proto` and `Preset.proto` descriptors byte for byte in the installed application. The comparison used the descriptors in the project's pinned SDK. There are three direct `BinaryPreset` fields among those command messages. The table separates editor evidence from the subsequent hardware checks.

| Message | Evidence | What it establishes |
|---|---|---|
| `SetlistPosition.UPDATE` | Recorded editor traffic | Selects an existing slot using its folder, position and factory flag. |
| 1 `Grid.UPDATE`, field 3 `preset` | Captured edits and [SDK observations](https://github.com/lexasoft123/qc-mcp/blob/main/CLAUDE.md) | Applies changes to the current grid. Sending a populated grid can leave old blocks in place. |
| 4 `File.CREATE` | Captured saves | Commits the working preset to the named destination. The observed request has no embedded preset. The pinned transport accepts a `binary_preset` argument here but does not use it to upload a grid. |
| 4 `File`, field 8 `preset_payload` | Editor sender methods for adding and modifying plug-in presets accept a `BinaryPreset`. Ordinary user-file methods have different arguments. | A binary payload exists in this family. Using it to install an arbitrary user preset remains unproved. |
| 15 `RecallPreset.UPDATE`, field 3 `preset` | The editor's `RecallPresetMessageSender::updatePreset` constructs an update with the supplied `BinaryPreset`, a request ID and no `reason` field. | Two hardware checks confirmed replacement. The message has no destination slot. The new grid was dirty, its working name was empty, and recalling the saved slot discarded the edit. |
| 4 `File.COPY`, `MOVE` and `SWAP` | Editor methods for user files construct actions 5, 4 and 8 respectively. The schema has `folder` and `to_folder`. Command 57 `BulkOperation` also has source and destination fields. | [The editor pairs source keys and destination indices](#compiled-sender-behavior-in-cortex-control-410). The index convention, collision handling and role of bulk operations still need a trace. |
| 40 `LocalBackup` | Editor chunk sender and installer, with `backup_json`, `is_last_chunk`, `can_apply_backup` and `applied_backup` in the schema | A separate whole-device operation. [Neural DSP's manual](https://neuraldsp.com/manual/quad-cortex) says applying a local backup replaces current content. Keep restore out of single-preset workflows. |

The distinction between an absent reason, `OTHER` (0), `UNDO` (1) and `SAVE` (2) matters. The [SDK notes](https://github.com/lexasoft123/qc-mcp/blob/main/CLAUDE.md) report a hang on an empty slot with `reason=SAVE`. Tone Lab never sends that operation.

### Hardware checks on CorOS 4.1.1

Both checks used the existing Tone Lab build slot. The bench recorded the original position, scene, clean state and preset before moving. It restored that selection and checked the result afterwards. Neither check issued a file write or a backup operation.

1. Two silent grids had disjoint Gain blocks and different labels. The update replaced the two-block grid with the one-block grid. The reply matched the request ID. Three independent preset reads showed the old blocks gone and the requested labels present. The first read completed about 0.83 seconds after starting the checks for the update.
2. The ordinary builder created a disconnected two-block grid with eight distinct gain values, scene bypass, labels and a footswitch assignment. After reading the resulting `.pb` back from disk, the loader applied it over the original build preset. An independent read matched the entire outgoing protobuf with only `name` set to the empty string. The unit reported unsaved edits. Recalling the build slot returned the previous saved preset intact and clean.

The second load took **1.39 seconds** including checking the build preset, disconnecting its input, sending the update and reading it back. The incremental build and read took **8.44 seconds**. These are individual measurements on the same example. They exclude the initial directory lookup, slot recall, connecting a guitar, any audio measurement and saving.

### How the desk uses it

`qc-api preset-file` previews a 4.1 message offline. [Wire tests](../tests/test_lab_wire_spec.py) compare the decoded protobuf to the complete source. With `--keep` or **Sounds → Presets → Import .pb**, the editable sound enters History. [Version storage](../lab/qc/versions.py) keeps the original bytes privately under `preset-versions/`. Reads and verified saves keep serialized copies of the device reply. These sources can contain MIDI, metadata and unknown fields. The engine never submits the archive as a whole to the unit.

[Native grid storage](../lab/qc/native.py) keeps eligible fields separately under `grids/`. Its [identity](../lab/sound/grid.py) combines the editable rows, routes and scene labels with a digest of the retained source. A change to `combined_splitter` can matter even if `splitter` is unchanged. The cache checks the firmware and fingerprint of the actual stored grid on recall. A damaged local file is left intact.

The desk checks the on-unit cache first. Direct loading through the [guarded unit](../lab/qc/unit.py) requires firmware 4.1.1, an existing named build slot and a complete compatible grid. A matching imported grid takes priority over generating a new one. It uses the build preset's identity, strips imported MIDI and file metadata, and keeps the build preset's tempo. It checks every stored output level, disconnects all inputs before replacement, and uploads with the inputs still disconnected. The loader requires a matching acknowledgement and a fresh request-matched read of the entire expected preset. An uncertain update stops the job before routing or saving.

The ordinary builder can handle other supported sounds, including some partial grids and external assets. An active split with additional controls or a side chain can require the original grid. Tone Lab refuses a projected rebuild that would lose those controls. An import does not install dependencies or unpack a backup. [Simulator tests](../tests/test_lab_native.py) cover the import, silent load, separate save, selection changes and failed verification.

### Generating a preset from a design

A design can leave most controls unspecified. The [assembler](../lab/qc/assemble.py) uses the values returned when the unit adds a fresh model, including typed cabinet selectors, hidden parameters and the complete block defaults. It learns only during an ordinary placement in the reserved build slot, after verifying that the old blocks and inputs are gone and before editing any controls. It never learns model defaults from the player's finished sounds.

Each processor pair gets a layout code from the firmware. A cost estimate alone cannot predict that code. In one eight-block row the measured code was 7 even though the estimated load appeared to fit on a single processor. The loader therefore requires a recorded assignment for the same ordered model IDs. Gaps between blocks do not affect their order. A known row can move between the two row pairs or be combined with another known row. A new order goes back to the unit for placement. Local files are private, versioned by firmware and checked by SHA-256. Missing or damaged files trigger real placement.

For supported serial designs on rows 1 and 3, the assembler fills in numeric controls, all eight scenes, bypass, scene labels, primary footswitch assignments and output levels. When it first learns a layout, it can apply the remaining controls together in one update. For fewer than five remaining operations it finishes incrementally. The next design with those rows can skip placement altogether. Split paths, expression assignments and unsupported bindings keep the existing builder. [Assembly tests](../tests/test_lab_assemble.py) exercise both paths, model refusal, stale blocks, cancellation and readback failures.

The following are single silent measurements on CorOS 4.1.1. Timing starts with the build slot selected. It includes disconnection, preparation, transfer and verification. Directory listing, initial recall, audio and saving are outside the measurement.

| Design | Ordinary build | Learning the rows | Generated with known rows |
|---|---:|---:|---:|
| 10 blocks, two amps and cabs, eight gain values, scene bypass and a footswitch | 13.80 s | 8.50 s | 1.63 s |
| 14 blocks across rows of six and eight | 11.15 s | 10.60 s | 1.74 s |
| 11 blocks combining previously learned rows with new values and switching | 12.98 s | Both rows already known | 1.63 s |

Independent reads of the generated grids matched the incremental builds byte for byte after accounting for the cleared working name. The checks used disconnected inputs and outputs. They verified stored parameter data and routing on the working grid. Audio equivalence and saving a generated grid to a new slot still need separate hardware checks.

### Remaining questions

The save and recall sequence after a direct update still needs a hardware check in an empty destination. Verify asset references, split paths, broader model combinations and actual audio separately. For file copying, trace the editor copying an existing preset to an empty slot. Inspect host-to-device messages separately from replies. A full preset arriving from the unit after a save proves only that it returned one.

## Coverage and collecting a single batch

The two editor captures on CorOS 4.1.1 reconstructed 4,153 and 7,771 messages. The results below cover those recordings only. The separate working-preset checks above exercised `RecallPreset.UPDATE` from the host, whereas the editor captures contained only `RecallPreset.READ` from the host.

| Evidence | Result |
| --- | --- |
| IDs observed in either direction | 42 of 72 command families across 11,924 messages. No unexpected IDs. |
| Families with recognized fields | 38. Recognized fields appeared in 214 of 463 top-level definitions and 210 nested definitions, totaling 424 of 848 fields. |
| Incomplete decoding | 32 opaque payloads across `CloudLogin` (12), `ProductForward` (10), `License` (7) and `CloudBackup` (3). One additional `CloudBackup` reply parsed with six unknown bytes and no recognized fields. |
| Editor method names | 163 distinct family and method pairs in 41 command families. Thirteen of those families had no recorded traffic. |

The editor retains sender method names for **13 families missing from the recordings**. These are `SceneCopy`, `SceneLabel`, `SceneColor`, `GigViewButton`, `LocalBackup`, `NeuralCapture`, `NeuralCapture2`, `Confirmation`, `ProcessDownloadsQueue`, `SuspendConnection`, `BackupsForward`, `LogsForward` and `UpdaterForward`. For example, `SceneCopyMessageSender` has a `copyScene` method and command 22 has `from_index`, `to_index` and `is_swap`. The compiled sender uses `UPDATE` for both copy and swap. Valid indices and persistence still need verification.

The other **17 families** lack both captured traffic and a recovered sender method name. These are `Diagnostics`, `ProductionAutomationMode`, `EnableCaptureOut`, `Screenshot`, `RecentSearches`, `Logs`, `GenericError`, `PresetSpeedTest`, `GainCalibration`, `Serialization`, `TestFarm`, `ProductionTest`, `LoadAutomatedTestPreset`, `SetTestPresetInputOutputPorts`, `SetTestPresetSplitMixPoints`, `GenerateTestPreset` and `RemoteControl`. Absence in this sample leaves support unknown.

For a new bench, find the current Quad Cortex address in USBPcap's device tree. Use USBPcap's device selector and start one bounded elevated capture before opening Cortex Control. Use one idle interval and a timestamp log. Change one control at a time, confirm its reply, restore the value, and move to the next item on the same recording. Keep the original preset and scene recorded separately. Use a Tone Lab slot for signal-chain edits. Give the recorder a deadline and let the same elevated worker stop its own capture. Run all decoding and comparison as the normal user. TShark can replay the same file repeatedly. [TShark manual](https://www.wireshark.org/docs/man-pages/tshark.html)

Remaining evidence gaps include standalone IR and capture file transfers, whole-backup containers, physical pedal movement, MIDI transmission, and looper record/play. Verify global gain, routing and phantom-power writes separately with safe monitoring. Leave account changes, firmware updates, factory reset and whole-device restore in the official workflow. The recordings provide no evidence for those operations' implementation or safety.
