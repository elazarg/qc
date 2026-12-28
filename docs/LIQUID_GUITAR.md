# What makes a guitar note feel liquid?

Research note for [Tone Lab’s transformation experiments](TRANSFORMATIONS.md).

**Working hypothesis.** A player asking for a drop of water might want a note that seems to gather,
pull into focus and release. It should still be possible to bend it or stop it with a finger.
Recognizing water in the result and wanting to play through it are separate judgments.

## Three things a reference can tell us

The beginning of Pink Floyd’s *Echoes* is a useful example. Keep three observations separate.

1. **What made the recording.** In a [1976 Capital Radio interview](https://www.brain-damage.co.uk/pink-floyd-band-interviews/december-31st-1976-capital-radio-pf-story-p.html),
   David Gilmour described Richard Wright’s piano through a Leslie. A particular harmonic came
   through unusually strongly. They kept the earlier recording because they could not reproduce
   that exact behavior. The [engineer’s account in Guitar World](https://www.guitarworld.com/gw-archive/interview-pink-floyds-nick-mason-engineer-john-leckie-discuss-making-meddle)
   also distinguishes the piano ping from the later guitar effect often called the seagull.
2. **Which properties might matter.** The guitar arriving under that ping is a distinct clue.
   [Bjørn Riis’s account of the Pompeii performance, reproduced on Equipboard](https://equipboard.com/pros/david-gilmour?gear=studio-equipment)
   describes a slide sustaining a high string with echo. This is evidence for a live technique.
   It cannot establish the precise processing of every guitar layer on the studio recording.
3. **What the listener imagines.** One possibility is that the recurring ping supplies a sense
   of discrete impacts and the smoother guitar supplies continuity and motion. A listener can
   imagine one instrument combining those properties, even while hearing the two sources
   separately. This interpretation is a hypothesis. The sources above document the performances.
   They cannot tell us which property evokes water for an individual listener.

For design, describe the imagined event independently of the reference. A close copy of the
recording could still miss it.

## Is the water in the note or in what came before it?

In [chapter 9 of *Pink Floyd and Philosophy*](https://elearning.shisu.edu.cn/pluginfile.php/71578/mod_folder/content/0/%5BGeorge%20A.%20Reisch%5DPink%20Floyd%20and%20Philosophy%20%28Popular%20Culture%20and%20Philosophy%29%20%28pdf%29%7BZzzzz%7D.pdf?forcedownload=1#page=70),
Ed Macan compares the opening piano to a drop hitting a pool in a cave. He places the
slow lead guitar a little over a minute in and describes the guitar fills around the
vocals as liquid. These are listening impressions. For the piano signal path, use
[the band's account of *Nothing Part 14*](https://archive.pinkfloyd.com/news/past_topics),
an earlier recording whose ping they kept for *Echoes*.

*Stay* offers another way to separate the cues. A [review of *Obscured by Clouds*](https://en.rockline.si/pink-floyd-obscured-by-clouds/)
describes Wright's piano alongside Gilmour's wah guitar. A [wah pedal](https://www.gitec-forum-eng.de/wp-content/uploads/2019/02/poteg-10-08-04-wah.pdf)
moves the frequency band it emphasizes. The string can hold its pitch as the vowel
changes. This suggests two comparisons, neither of which requires guessing the pedals
used on *Echoes*.

1. **Context.** Play a single bend twice. Precede the second copy with a short, higher
   pick that ends before the bend starts. Use identical samples for the target note.
   Reverse the order on another pass. A difference here would support a role for
   [auditory context](https://pubmed.ncbi.nlm.nih.gov/21281092/) even without overlap.
2. **Movement.** Cross the played pitch and a held pitch with two treatments of the same
   string. Keep its natural tone in one and briefly emphasize its second harmonic during
   the bend in the other. Use the same emphasis curve for both pitches and match level
   through the note. If the held note suggests movement, some of the gesture can live
   in tone alone. If both changes together work best, vary their relative timing next.

## How much pitch does a drop have?

There is a difference between the instantaneous frequency of a resonance, the note a listener
could sing back, and the impression of motion inside that note.

In a common dripping-tap case the drop enters a pool, a cavity closes, and a trapped bubble
oscillates. In [Phillips et al. (2018)](https://doi.org/10.1038/s41598-018-27913-0), preventing
bubble formation removed the plink. The researchers filmed the oscillation of the bubble
and proposed that motion of the surface couples that oscillation to the air.
Some of their measured plinks were around 8 kHz. That is one experimental condition, well above
most guitar fundamentals. A splash, a drop hitting a hard object and a single bubble in water
are different sound sources.

For a spherical air bubble in water near atmospheric pressure, the Minnaert approximation gives
`frequency in Hz ≈ 3,280 / radius in mm`. The radius belongs to the entrained **bubble**.
The table also uses [van den Doel’s synthesis model, equation 5](https://repository.gatech.edu/bitstreams/d5d2bbeb-62d6-47fa-960d-8524b5a987ee/download)
for amplitude decay rate `d = 0.043 f + 0.0014 f^(3/2)`. At `1/d` the amplitude is about 37% of its
initial value. These are model estimates. They exclude the initial impact and reflections.

| Resonant frequency | Implied bubble radius | Time to 37% amplitude |
| ---: | ---: | ---: |
| 110 Hz | 29.8 mm | 158 ms |
| 330 Hz | 9.9 mm | 44 ms |
| 660 Hz | 5.0 mm | 19 ms |
| 880 Hz | 3.7 mm | 13 ms |
| 8,000 Hz | 0.41 mm | 0.74 ms |

The lowest row in frequency would require a very large bubble. Simple spherical models have
limits there. In van den Doel’s small study, 19 people rated synthetic examples against their
idea of a water drop. Intermediate bubble sizes fared well. A rising pitch helped some of the
larger bubbles more than the smallest ones. This is a test of association, with a limited set
of stimuli. It does not define a universal target.

**The design conflict.** With strict bubble physics, moving up an octave changes the size and
decay together. On a guitar the player may want to transpose a phrase while keeping the same
impression of size. And although a very short sound has a measurable frequency, listeners
discriminate frequency changes less precisely as tone duration decreases in
[controlled pure-tone tests](https://pubmed.ncbi.nlm.nih.gov/6738037/). A stable musical note
and a brief liquid gesture can comfortably occupy different aspects of the same sound.

## Why an overlay can sound like two things

[Darwin’s review of auditory grouping](https://pubmed.ncbi.nlm.nih.gov/21223942/) describes
how common onsets and harmonic relations help listeners assign components to a source. Consider
a guitar that rings steadily while a new high component starts late, slides independently,
then dies away. Those differences can make the two contributions easy to hear separately.
An octave relationship alone cannot guarantee that they fuse. Conversely, several parallel DSP
branches can support one perceived event if their evolution is coordinated.

The bubble voices in the [Water processor](../research/water.js) make a pressure pulse from the first 12 ms.
Tuned and Ripple also estimate the period over the first 24 ms. After that, most of the resonant
output runs autonomously. The filtered string path can carry a later bend independently. This
is a concrete explanation for how an effect can feel triggered without involving MIDI at all.
Reducing reverb can expose the problem. It cannot restore control over a resonance that has
already stopped taking input.

## An alternative instrument

**Keep the played pitch. Move the emphasis inside the note.** A shift in the relative strengths
of the harmonics can sound like movement even if the fundamental stays still. [Allen and
Oxenham (2014)](https://pubmed.ncbi.nlm.nih.gov/24606275/) found that brightness and pitch
can interfere with judgments of each other. [McDermott, Lehr and Oxenham (2008)](https://pmc.ncbi.nlm.nih.gov/articles/PMC2841133/)
found that listeners can track contours carried by brightness. These results motivate an experiment.
Neither study establishes which movement evokes water.

One candidate behavior for a **single note** follows.

- **Contact.** Retain a trace of the pick’s timing and strength. Round the initial high-frequency
  scrape. Do not introduce a second click.
- **Gather.** Over a short fraction of the note, favor a small group of its own harmonics.
  Move emphasis from the lower to the higher ones and allow it to ease back. Try the reverse
  direction as a control. Keep the original pitch and timing.
- **Ring.** Feed the resonance from the vibrating string throughout the note. A bend should carry
  the bright part with it. A new attack should have a different effect if the previous string
  is still moving. Avoid restarting the entire chord when the next string is picked.
- **Release.** Let a deliberate mute quench the resonance. Compare this with a version that
  briefly escapes when the player lets go. A drop can suggest the instant of separation as
  strongly as the impact.

This is a testable intention. A moving filter over the input is a cheap first realization.
When there are too few strong harmonics it may merely make the note quieter. A complementary
approach is to redistribute energy between neighboring partials that follow the string.
Pitch tracking has costs on chords, so start with the filter and check the failures explicitly.

## Comparing similar impressions

Two notes can both suggest a drop faintly, yet one can be much more convincing. Play
three at a time and mark the strongest and weakest impressions. If two tie, mark only
the one that stands apart. Allow a three-way tie. A relative win tells us nothing about
whether the player would call that note a drop in isolation.

For nine examples, shuffle them into a three-by-three square. Compare each row, each
column, and each diagonal in both directions, wrapping at the edges. This gives twelve
triples. Every example occurs four times and meets each other example once. Keep the
three parallel lines together so even the first three rounds cover all nine examples.
Vary the playback positions and hide the source names during the comparisons.

If the tune gives the notes away, remove the preceding notes and align the starting
pitches. Shift the pitch by a constant interval so the bend keeps its timing and extent
in cents. Match loudness and flag recognizable gestures. These edits can also change
the tone. Test the background separately with two versions of the same untransposed
lead, holding its level and stereo position steady while varying the accompaniment.

## Separating the bend from the tone

**Test the direction of the change.** A rising note can get purer as it climbs. Measure
energy above the main pitch band relative to energy in it at the attack, halfway up the
bend in cents, and after the pitch settles. Use bands wide enough that the fundamental
stays inside the lower band throughout. Compare with a straight note at the same elapsed
times. The upper harmonics of a pluck can fade even when the pitch stays still.

Run the same measurement on dry input and processed output. An effect that brightens
the bend can reverse a useful change already in the playing. To check which part matters,
swap attacks between two notes in the same register. Match level and phase at the join,
finish the crossfade before the bend, and verify that the remaining samples are identical.
Ask separately whether the attack changes the kind of drop and whether the note still
suggests a drop at all.

Would the same sound suggest a drop if the finger stayed still? Turning off a programmed
sweep leaves the original bend in the recording. To separate the two, start with one picked
note and make three versions. Hold the initial pitch, keep the played bend, then bring the
same rise closer to the pick. Keep the peak pitch of both bends and the timing of the release.

Use [bend.py](../research/bend.py) on a single isolated 48 kHz note with a clear fundamental.
Give `contour` a rough frequency and the start and end times of its reliably pitched portion
in seconds. It estimates frequency from the phase of the filtered fundamental. Call
`retune(note, hz, hz[0])` for the held version. A new frequency curve instead of `hz[0]`
lets the rise move relative to the pick. The method changes the common phase advance of
the harmonics, keeping their measured amplitude curves and the residual in place.

Run the comparison twice. First edit the **output** of one effect pass. The effect has
already reacted to the hands, so only the estimated pitch movement changes. Then edit
the **input** and play all three through the same effect. If the second comparison sounds
different, the changing pitch also affects how the processor responds. Check the same
three inputs dry to see what the tone contributes.

This is an approximation. Finger pressure and string tension can change the tone as well
as pitch. Those changes remain in the held version. Chords, slides between strings and weak
fundamentals can defeat the separation. If the faster rise works better, speed and timing
still need separate tests.

## Trying the sustained version

In **Cavity → Your bend**, hold a steady note for half a second before bending. Leave
reverb off. Play the same recording with **Contact** at zero, 50% and 100%. The first
version swells in. The others let more of the string through at the pick. Detail outside
the main pitch band fades faster than the rest of the attack. There is no added pitch
sweep. After 72 ms the three outputs should match until another pick is detected.

Contact changes both level and tone. To test whether the attack suggests a particular
material, hold its level envelope steady and vary the balance between the main pitch band
and the rest of the string. Does the same bend feel different after a brighter attack?

Now hold Contact steady and compare **Bend effect** at zero and at 80%. Keep the gain the same.
The attack and steady portion should match. The extra sound should grow during the pitch
movement, then recede as the pitch settles. Repeat with the bend later in the note. If the
change still comes at the same time after the pick, the effect is tracking the wrong event.

Here the player supplies the entire pitch curve. The processor follows how far the string
has moved from its recent pitch in either direction. As the string moves, energy from its
upper partials passes through a series of short allpass filters. Different frequencies take
different times to pass through. Their contributions spread across the two channels, and
the string level controls how quickly a mute cuts them off. The change can also be heard
in mono. A difference in the waveform verifies when the response happens. Whether it feels
like water remains a listening question.

The **Cavity** voice takes its cue from mouth clapping. In the
[performance instructions for Maya Verlaak's *Scacciare Pensieri*](https://maya.ricercata.org/verlag%20scorepictures/ScacciarePensieri%28p1-4%29.pdf#page=4),
the hands direct a puff of air toward the mouth and the player shapes the mouth to choose
a pitch. The three pick-driven options borrow this division of work. Pick texture sets the pressure
pulse, the note tunes a single resonance, and the string continues to feed it. The sweep
directions and timings are hypotheses about the gesture, without measurements of a mouth.

Compare Rise, Still and Fall on the same two picks. First focus on the instant of contact.
Then listen to the bend after the attack. Which version sounds like a single object changing
shape? Set Puff to zero to check how much of the effect survives without the pressure pulse.
Leave reverb off throughout. A mute before 24 ms can still be heard later because the filter
processes the entire waveform with that delay.

The **Crystal** voice in [Water](TRANSFORMATIONS.md#playing-a-water-drop) tests the material of
the whole note. A short, bright attack can leave a rounded pitch sweep clearly audible underneath.
Here the string controls every ringing mode for the entire sustain. Some of those modes fall
between the harmonics of the string. Their frequencies and decay times are design choices.

Keep reverb at zero. First play the same bend through Crystal at both registers. Pick one register
and change only **Bend**. At zero, a gradual bend leaves the ringing pitch nearly stationary.
At full, all the modes move together. In between, the low modes can carry a bend while the
higher ones resist it. Check the release as well as the pick. If the note seems to belong to a
different instrument halfway through, a brighter attack alone is unlikely to help.

The **Spread** voice in [Water](TRANSFORMATIONS.md#playing-a-water-drop) uses the vibrating string
through the entire gesture. Start with a bend over a long note and turn Scoop to zero. Compare
that with a short scoop followed by the same bend. The added pitch motion lasts a small fraction of
the time allowed for the harmonics to spread. A fast bend also changes the filter emphasis. Check
whether that makes the gesture more coherent or exaggerates it.

Listen in mono as well as stereo. The widening side signal cancels when summed to mono, while
the changing tone remains. The effect estimates one predominant period at a time. A chord can
steer it toward a different harmonic. The spread follows elapsed time since a detected pick,
so a live note might end before the full movement is heard.

## Small experiments that distinguish the interpretations

Use one phrase with separated picks, a held bend and a deliberate mute. Keep reverb, delay and
an independently audible dry path off. Match perceived level across versions without leveling
each note. Change one property per comparison. Rotate which version comes first and use neutral
labels. A listener can prefer neither.

| Comparison | What it can establish |
| --- | --- |
| Identical note with either stationary or briefly moving harmonic emphasis | Whether internal motion helps even when pitch is held fixed. |
| Moving harmonic emphasis versus an actual pitch scoop with a fixed spectrum | Whether the feeling comes from changing color or bending the note itself. |
| Same motion at contact versus at release | Whether the drop feels like landing or letting go. |
| Identical first 40 ms, then either continued playing or a mute | Whether the fingers still control the sound after the attack. Measure how much the output changes. |
| Identical processing, alone and amid sparse contrasting notes | Whether the surrounding events contribute to the association. |

Ask separately which version feels closer to the imagined gesture, which sounds most like literal
water and which preserves the player’s touch. Then try unfamiliar playing. Add room sound only
after choosing the behavior. Independence of the controls is useful even when the resulting
waveforms have a nonzero inner product.

When words run out, a brief vocal imitation can communicate a contour. In
[Lemaitre and Rocchesso (2014)](https://pubmed.ncbi.nlm.nih.gov/25234894/), vocal imitations
were particularly useful for identifying unfamiliar effects. An imitation can specify whether
the sound opens, pinches shut or disappears suddenly. The guitar can still supply the timbre.
