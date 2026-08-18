# Sound

Half the film. Gets a tenth of the attention. A well-cut film with bad sound reads
as amateur instantly; a plain film with good sound reads as professional.

## The scratch voice

`narrate.py` synthesises a temporary VO so the edit can be cut to real timings long
before anyone books a booth or records a take. It is not a compromise — it is how
the film gets its shape.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/narrate.py" \
  --script script.json --outdir audio/ --voice en_US-ryan-high \
  --align-shotlist shotlist.json
```

**Pace is calibrated, not taken.** Raw Piper runs at roughly 3.3 w/s; nobody
narrating a corporate film goes above about 2.6. So the script is synthesised once
to measure, then re-synthesised at a corrected `length_scale` to land on
`--target-wps` (2.5). Without that step every duration in the film is a third short
and collapses the day a real read arrives — which is the one failure this whole
stage exists to prevent. Use `--target-wps 2.3` for a slower, more considered film,
`2.7` for something punchier, or `--length-scale` to set the pace directly and skip
calibration.

Voices (Piper, offline, downloaded on first use):

| voice | character |
|---|---|
| `en_US-ryan-high` | warm male, measured — the default, best for executive register |
| `en_US-lessac-medium` | neutral male, slightly brighter |
| `en_GB-alan-medium` | British male, drier |
| `en_US-amy-medium` | female, clear and even |

Synthesise one beat and listen before committing to the whole film. The voice sets
the film's register more than any visual choice.

## Lead and tail — the film's pulse

```json
"audio": {"lead": 0.55, "tail": 0.95}
```

**Lead** is silence before each line. The viewer must *see* the shot before being
told about it — without lead, every cut feels like it is chasing the voice.

**Tail** is silence after. Cutting on the last syllable is the single most common
amateur tell in corporate video. The line needs somewhere to land.

| register | lead / tail |
|---|---|
| executive, considered | 0.55 / 0.95 (default) |
| standard explainer | 0.45 / 0.75 |
| punchy, social | 0.30 / 0.50 |
| reverent, vision film | 0.80 / 1.30 |

These two numbers change the feel of the film more than anything else you can set
in one line. If a cut feels rushed, this is almost always why.

## Words per second

`narrate.py` prints the rate per beat. **Above 2.8 w/s the audience stops
following.** The fix is fewer words, never faster delivery — the difference between
2.5 and 2.9 is the difference between authority and anxiety.

If a beat is over, cut the beat, not the pauses.

## Swapping in a real recording

Direct the read against the scratch track. Give the reader `audio/timing.json` and
these notes:

- Match the *pacing* of the scratch, not the delivery — it is a metronome, not a
  performance.
- Down at the end of sentences. Upward inflection reads as uncertainty.
- Slow down for numbers, speed up through subordinate clauses.
- Room tone at the head and tail: record five seconds of silence in the same space.
- One take per beat, three takes each, pick per beat. Nobody nails ninety seconds
  continuously.

Then put the recording at `audio/vo.wav` and re-cut. If the read is close to the
scratch, the film barely moves. If it is not, re-time by hand — `timing.json` has
every beat's start.

Technically: 48 kHz, 24-bit, mono is fine. De-ess and high-pass at 80 Hz before it
reaches the edit. `loudnorm` in the assembler handles the rest.

## Music

```json
"audio": {"music": "audio/bed.wav", "music_gain_db": -22}
```

The bed is looped to length, side-chain ducked under the voice, and mixed. It
breathes out of the way of each line and swells in the gaps — which is what makes
a film feel scored rather than soundtracked.

**Where the bed comes from:** generate it. Load `score-film`, which reads the
film's argument, proposes a few musical directions, and generates the chosen one
with Google Lyria at the film's exact runtime. It handles the two things below
that are otherwise fiddly — length and ending — and it stores the prompt, model
and seed in the shot list so a series of films can be scored identically.

**Choosing:** one instrument or texture, no melody that competes with speech, no
drums that fight the cutting rhythm, and something that can loop without an obvious
seam. Ambient, minimal piano, sustained strings, low synth pads. Avoid anything
with a strong four-bar hook — the audience will start following the music instead
of the argument.

**Level:** −22 dB is the starting point. **If you can follow the tune while someone
is speaking, it is too loud.** −26 for a serious register, −18 for a launch film
where the energy is the point.

**Ending:** the bed must *resolve*, not stop. `score-film` fades the last 3.5
seconds for exactly this reason; if you brought your own track, trim it so its
last phrase lands on the final fade. A film whose music cuts off mid-phrase feels
cancelled rather than finished.

**Rights:** generated beds are yours, and carry a SynthID watermark. If the user
brings their own track, only use music they have cleared — ask; do not assume, and
do not source it for them.

## Loudness

The assembler normalises the final mix to **−16 LUFS, true peak −1.5 dB**. That is
right for web, internal players and most platforms.

- **−16 LUFS** — default. Web, embeds, internal.
- **−14 LUFS** — YouTube exclusively.
- **−19 to −23 LUFS** — broadcast, if it ever gets there.

Verify on the actual file, not on intent:

```bash
ffmpeg -i out/film.mp4 -af volumedetect -f null - 2>&1 | grep -E 'mean|max'
```

`max_volume` at 0.0 dB means clipping — something is wrong upstream. Target max at
or below −1.0 and mean around −18 to −20.

## The silence

Give the film **one beat with no voice**, about two-thirds through. Picture and
music only, three to five seconds.

It is the moment the film stops being a presentation and becomes something made.
It also gives the audience a place to catch up on everything they have been told,
which is the practical reason it works. Nearly every good corporate film has one,
and nearly every bad one does not.
