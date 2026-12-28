# What should change when I play?

Design direction for Tone Lab, December 2026. The examples below are proposals for future iterations.
The [README](../README.md) describes what works today.

**Start with the performance. Describe precisely what to change and what to preserve. Then find the
closest way to do it on the equipment available.** A pedal chain is one possible answer. Keep the
description so we can try a better answer later.

## The guitar is already doing something

By the time the signal reaches Tone Lab, the fingers, pick, strings, pickups, wiring, guitar controls
and anything else before the input have shaped it. *Dry* means recorded at that point. It carries
the player's timing, touch, noise, dynamics and choice of gear. Flattening the spectrum or matching
every note's level could destroy exactly what the player wants to keep.

| Question | What to keep track of |
| --- | --- |
| What arrived? | The **source**, usually dry guitar, where it was recorded and at what level. A take includes both the instrument and the playing. |
| What should change or survive? | The **intention**, in the player's words, including what would count as going too far. |
| What should happen for each input? | The **transformation**, including how it responds to earlier notes, time and controls. |
| How can we do it here? | A **realization**, such as a particular chain on the Quad Cortex, with its costs and limits. |
| What came out? | The **result** for this particular performance. One recording alone cannot tell us how the transformation treats a different performance. |

The simplest transformation returns the input unchanged. Use it as the origin for comparisons and
keep the dry signal available as an ingredient. For a revision, the player may want to preserve
everything about A except one quality. Compare the revision with A as well.

Changing guitars makes two different wishes possible. **Keep the transformation** so that the
differences between instruments come through, or **keep the intention** and adapt the transformation
to the new source. For instance, one pickup may already give enough definition. Applying the same
treble lift to both could make it harsh. Respect the instrument chosen on the desk and the original
instrument and pickup setting of each take. Never silently relabel a recording.

## One request, several ways to realize it

> Let the pick come through cleanly, then let the held note roughen. Keep the difference between
> soft and hard picking.

An executable first interpretation could let the dry attack through, then fade towards a saturated
copy as the note settles. Specify how to detect the onset, how long to wait, the fade, the saturation
curve, how the two paths align and what a second onset does during the fade. A precise rule can still
be a poor interpretation. Try a rapid second note and a chord whose strings arrive one at a time.
Does each string send the whole chord back to clean? Ask the player to judge that behavior.

| Candidate | What to expect and check |
| --- | --- |
| One fixed IR | Can shape the pick's spectrum. Cannot switch the blend according to a detected onset or generate saturation harmonics. |
| Dry and driven paths at a fixed blend | Can keep some attack and add harmonics. Check whether the same blend dirties the attack or leaves too little drive on held notes. |
| A blend controlled by the attack | Can follow the requested timing if the target supports the detector and routing. Check for false triggers, phase cancellation and loss of picking dynamics. |

Render the rule offline first when possible. Keep that version separate from each approximation.
For live software, count latency and computation. For the Quad Cortex, check the actual blocks,
routing, processing budget, scenes and available assets. A single IR, a capture or a physical
pedalboard imposes different limits. Compare what each can reproduce. Keep the unmet part of the
request visible even when the best available approximation is musically useful.

In shorthand, let `T` be the desired transformation and `R` a realization that fits the target.
For each performance `x`, compare `R(x)` with `T(x)`. Seek the smallest error across the playing
that matters, subject to what must be preserved. If two realizations are equally good, prefer the
simpler one. When all we know is the player's request, record the tests it suggests and leave
unspecified behavior open. A request need not define a unique ideal waveform.

## A small vocabulary for building transformations

Pedals bundle operations that recur in other pedals. An EQ, a static cabinet response and a fixed
echo can all be expressed by convolution given enough time. A compressor and tremolo both multiply
the audio by a changing gain. What drives the gain makes them different.

Try the following vocabulary before adding a special case for another device.

| Operation | Examples |
| --- | --- |
| Scale and add | Gain, polarity, a dry blend, stereo mixing |
| Map a value through a curve | Clipping, rectification, a gain law |
| Remember and retrieve | Delayed samples, an envelope, time since the last attack, a variable read position |
| Multiply signals | Apply an envelope, tremolo, ring modulation |
| Supply another signal | A clock, oscillator, noise, expression pedal or second input |

Connect these in **series**, in **parallel**, through **feedback** that carries state forward,
or as **control** where one path changes another's behavior. A branch can measure the playing
without ever being mixed into the output. A delay with a moving read position can produce chorus.
Feeding part of its output back changes the resonances. Check stability, latency and headroom
where paths meet or recirculate.

This is a candidate vocabulary, with convenient operations such as convolution built on top.
Small, easy to use and mathematically independent are different goals. Keep a higher-level
operation when it makes a musical intention easier to express or a realization cheaper to run.

## What can we separate by measurement?

Start with the best linear approximation for a chosen collection of inputs. For input `x`, measured
output `y` and fitted impulse response `h`, the residual is `y − h * x`, where `*` means convolution.
The fit depends on which performances, input levels, time span and errors we weight most heavily.
A clean verse and loud chords may give quite different answers for the same amp.

For a first experiment, try fitting successively richer models to the same recordings.

1. **Linear response.** Fit an IR long enough to include the relevant delay and decay.
2. **Waveform shaping.** Add functions of individual sample values, such as powers of the input,
   allowing the shaped signals to be filtered. This covers parallel branches of waveshaping and EQ.
3. **Interactions over time.** Add products of samples from different times. Check whether the
   same note after silence and after a loud chord needs different treatment.
4. **Variation across repeats.** Replay identical input from a known starting state. Investigate
   free-running modulation, controls, noise and timing drift separately.

The first three fits can use nested linear spaces of features. With least squares, the same weighting
and an exact projection at each step, the **increments** between those fits are orthogonal on the
fitting data. That means their energies add without cross terms there. It gives no guarantee of
independent audible qualities, unique physical stages or the same split on another guitar. The order
in which we add features affects which gets credit. Repeated passes are a separate check. The
remaining error can include a short IR, poor alignment, missed dynamics or noise.

For two proposed Shape moves, start from the same sound and subtract its output from each changed
output. Compare those two **differences** over the same playing. If both are measurable, their
normalized inner product tells us how closely the changes align in waveform space. A value near
zero suggests orthogonality on these inputs. Also check whether turning either knob
moves the quality the other is meant to control, and whether turning both together still works.
Those are the tests that matter to the player.

This direction draws on [best linear approximation](https://arxiv.org/abs/1607.01217) and
[Wiener and Volterra expansions](https://www-home.fh-konstanz.de/~mfranz/Publications_files/mlsp04.pdf).
Higher orders quickly become expensive. The practical question is how few terms explain changes
the player cares about on fresh playing.

## How to judge an approximation

Use the same dry phrase and starting conditions for comparisons. Preserve the input level into
nonlinear stages. Compensate for measurement latency without removing intentional delay. Match
playback loudness for blind comparisons while keeping gain and dynamic changes available to measure.

- **Measure the requested change.** Compare attacks and sustains separately, harmonic levels on
  single tones, intermodulation on two tones, decay after a stop, or stereo balance as appropriate.
- **Test what should survive.** Compare the soft-to-firm level difference before and after processing,
  or the contrast between pickup settings on the same gesture. A better average spectrum can still
  hide a lost attack. Report the trade-off before combining errors into a score.
- **Try unfamiliar playing.** Reserve whole takes for evaluation. Include quiet and hard attacks,
  chords, muted notes, rests and changes of pickup where relevant. Say which inputs the result covers.
- **Play through it.** Replaying a phrase holds the fingers constant. A live player may pick more
  softly into compression, leave space for an echo or lean into sustain. Only playing can test that
  feedback loop. Keep the player's preference distinct from the measured error.

## Where to start in Tone Lab

1. **Use the IR sketches as known cases.** [The offline generator](../research/irs.py) spans
   approximations of familiar speakers, invented cabinets, resonant bodies and spaces, and unusual
   filters. Compare Felt with Porcelain, try the vowel in Open Mouth, then compare Upstroke and
   Downstroke. The last pair has identical spectral magnitude and opposite time order. A comparison
   that calls them identical misses what happens to a pick attack. Try the short and long versions
   separately to expose the cost of a limited IR length.
2. **Decompose one driven amp.** First recover a known linear filter, a static clipper and a processor
   with known memory from synthetic examples. Then use paired dry and processed takes for one amp.
   Audition each successive reconstruction and its residual. Keep the extra complexity only if it
   helps on held-out playing. The simulated unit can test the workflow. It cannot validate amp tone.
3. **Carry one intention through a round.** Keep the request, preservation tests and ideal behavior
   alongside the three designs. Reuse A/B, Shape and Difference to compare the realizations. When a
   closer realization becomes possible, try it beside the kept sound without overwriting it. Existing
   sounds can stay playable even when their original intention is unknown.

Build on the [instrument profiles](../lab/hearing/profile.py), [test signals](../lab/hearing/probe.py),
[measurements](../lab/hearing/measure.py), [Shape checks](../lab/sound/knobs.py) and
[design validation](../lab/sound/design.py). Keep [playing first](PLAYING_FIRST.md). The experiments
can begin offline, with no new desk controls. Personal takes, fitted models and results stay local.

## An experiment you can hear

Run the [amp study](../research/amp_study.py) from the project root, giving it a new folder.

```powershell
.\.venv\Scripts\python.exe -m research.amp_study personal\amp-study
```

Open `Listen.html` in that folder. The page contains the audio and the fitted IR. It works offline.
The target is a synthetic clipper with gain recovery feeding a hand-drawn speaker IR. The model
deliberately uses a different clipping curve and recovery time. The two audition phrases never enter
the fit.

- **Same note twice.** The dry notes are identical and the chord ends well before the second
  note's 1,024-sample history begins. Compare **Target**, **IR only**, **+ Drive** and **+ Memory**.
  A fixed short IR after a memoryless clipper must treat the two notes alike. Reverse the contribution
  of the last fit with **Flip memory**. A component that helped explain a sound can become a new effect.
- **Riff.** Try **Hear only what’s missing** at each step. A large difference can come from gain or
  timing. A small one can matter if it lands on the pick attack.

The [fitter](../research/decompose.py) starts every take at rest. It filters the input, a clipped
copy, and the change to that copy from a gain controlled by recent input level. It fits the first
signal, then the first two, then all three. Mix the **differences between fits** to hear the
orthogonal contributions. Only the first fit exports as one IR. The remainder closes the sum on
each known recording and cannot predict a new performance.

For recorded pairs, keep a common input gain, check alignment, and reserve entire takes before
choosing the model. State which channels were compared. Check the value of longer filters separately
from the value of more branches. Three 256-tap filters use fewer coefficients than one 1,024-tap
filter, though clipping and tracking the envelope also cost work. Report both the error on fresh
playing and what the player heard.

## Playing a water drop

**Intention.** Each pick should sound like a drop hitting water. Keep the timing, strength and
texture of the attack. A string left ringing should make one drop. Can the drop itself carry
a slide or a bend as the note spreads out?

Run the [Water page builder](../research/water.py) with a new output folder. Optionally append
paths to dry 48 kHz WAV files to embed them. Treat the resulting page like the recordings themselves.

```powershell
.\.venv\Scripts\python.exe -m research.water personal\water-player
```

Open `Water.html` in Edge. Open a recording or choose a dry guitar input under **Play through it
live**. The effect takes the first channel. Playback and WAV export use the same [processor](../research/water.js).
The browser plays through the default output. Live monitoring may have additional latency. The
offline Water tests use Node.js to run the processor without opening an audio device.

**Realization.** A small air bubble can drive the characteristic plink when a droplet falls into
water. See [Phillips et al.](https://doi.org/10.1038/s41598-018-27913-0) and the model of
[frequency, damping and pitch rise by van den Doel](https://repository.gatech.edu/bitstreams/d5d2bbeb-62d6-47fa-960d-8524b5a987ee/download).
The guitar mapping is an artistic choice. The player offers four different ways of making
the sound respond to the hands.

**Moving cavity.** Cavity starts with **Motion** set to **Your bend**. **Contact** brings
out the first 72 ms of the string after each detected pick. At zero the note swells in
softly. A straight note stays centered. A bend changes the emphasis on the upper harmonics,
swells the note and spreads part of the vibration across the stereo image. **Bend effect**
scales that response. At zero the played bend remains audible. **Spread time** sets how
slowly the stereo image opens and then settles. The processor delays the signal by 24 ms
for pitch analysis. Reverb starts at zero.

The processor compares the pitch with a moving average of the recent pitch. It resets this
reference during a pick and on abrupt jumps. A slow enough drift may go undetected. A slide
or wide vibrato can sound like a bend to the tracker. Test one string at a time.

The three other choices for Motion use a pressure pulse from the pick. **Puff** sets its
strength. The first 24 ms of the pick set a center near twice the estimated pitch, limited to
410–1800 Hz. An uncertain estimate gives 900 Hz. Rise starts below that center and Fall
starts above it. Both then move up slowly. Still holds the center fixed for the note while
retaining the changes in damping and stereo width. All three pass the played bend through.
To hear a note with its original pitch movement removed, use the
[single-note comparison](LIQUID_GUITAR.md#separating-the-bend-from-the-tone).

**Ringing glass.** Crystal measures one pitch, the strength of the string
and the sharpness of the pick. These drive the entire sound of thirteen ringing modes. Several
lie between harmonics and close pairs beat against each other. The input envelope is delayed
18 ms to give the pitch estimate a head start. Muting the string takes away the energy of all
the modes. Spread time sets the pace at which the upper tones grow wider and more prominent.

Crystal starts an octave down. Choose **As played** to keep the original register. Turn **Bend**
up to let all the modes follow the string closely. Lower it to steady the upper tones and reduce
the amount of pitch movement in the lowest pair. Rapid pitch changes can be mistaken for a
new note. The pitch estimate is continuous and the mode frequencies never snap to a note grid.

**Continuous string.** In Spread the pitch estimate steers two filters throughout the
note. A brief octave emphasis marks the pick. The focus then moves slowly across the harmonics
while the stereo image opens. A bend can move that emphasis forward without a second pick.
Spread time sets the pace. Scoop adds a brief pitch rise by varying the delay of the whole signal.
At zero Scoop the player's own bend remains. Reverb is independent and starts at zero.

**Triggered bubble.** The other four voices use the following steps.

1. Follow the full signal and its high frequencies at different speeds. A rise in either band or
   a quick return after the pick damps a string can start a drop. Pass a short burst of actual
   string sound through at contact.
2. Use the first 12 ms of the attack to set the pressure pulse and strength. In **Drop** and
   **Pool**, a harder attack at the same brightness makes a louder, lower drop. A brighter pick
   at the same strength raises it. The resonances rise in frequency as they decay.
3. In **Tuned** and **Ripple**, estimate the period from 24 ms of playing. Let the main resonance
   rise from below and settle on a multiple of the measured frequency. The multiplier defaults to
   two, an octave up. Move Pitch all the way left for unison. Ripple slows the decay. Neither
   quantizes the pitch. Both use the free response when the period is uncertain.
4. **Guitar mix** brings back filtered string sustain. **Reverb** adds the output of a stereo
   reflection network after the drop. Both start at zero and stay put when switching sounds.
   Independent controls do not imply mathematically orthogonal waveforms.

**What to test.** Play a quiet note just after a loud one. Try a chord, a bend, and two rapid picks.
The detector groups attacks within about 79 ms, so a strum can become one splash and a fast trill can
lose a drop. Tuned and Ripple estimate one pitch at the attack. A later bend or a slow swell may
only come through Guitar mix. One fixed IR can reproduce the ringing of a particular drop. It
cannot use the next pick to choose a new bubble size.

[What makes a guitar note feel liquid?](LIQUID_GUITAR.md) considers a different target for the
same experiment and how to tell which part of the gesture matters.
