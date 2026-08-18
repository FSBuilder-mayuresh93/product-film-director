# The direction library

A **direction** is a musical decision, saved as a file so it can be auditioned,
regenerated identically, and reused across a series of films. They live in
`${CLAUDE_PLUGIN_ROOT}/music/directions/`.

## What ships

| direction | sounds like | use it for |
|---|---|---|
| `restrained-systems` | low pad, occasional piano, almost no movement | infrastructure, platform, governance, architecture — anything that must sound like an engineering decision |
| `quiet-urgency` | pulsing low strings, felt rather than heard | incidents, outages, risk, cost of inaction |
| `open-horizon` | warm strings opening in layers | vision films, leadership, the resolution of a launch |
| `precision-clockwork` | interlocking muted marimba figure | automation, workflow, orchestration, throughput |
| `late-night-ops` | dark wide ambient, no melody | 3 a.m. pager, on-call, resilience, cold blue footage |
| `bright-momentum` | arpeggiated synth, light forward pulse | launches, teasers, social cutdowns under 45s |
| `human-scale` | close felt piano, a little imperfect | customer stories, people, testimonials |
| `weightless-modern` | glassy tones, wide and synthetic | AI, agentic systems, abstraction, generated atmosphere |

## Choosing from the subject

Start here, then adjust for the film's *argument*, which matters more than its
topic.

| the film is about | start with | because |
|---|---|---|
| an outage, an incident, a risk | `quiet-urgency` | pressure without panic; the audience must feel the cost |
| a platform, a control plane, a standard | `restrained-systems` | credibility comes from restraint; movement reads as selling |
| automating a manual process | `precision-clockwork` | the satisfaction is in the reliability, and the music can enact it |
| an AI or agentic capability | `weightless-modern` | the subject has no physical form; warm acoustic instruments make it a lie |
| where the company is going | `open-horizon` | the last beat is the point, and it has to be earned |
| a person or a team | `human-scale` | anything produced sounds like a corporate video about a person |
| a launch, a teaser, a 30s cut | `bright-momentum` | short films have no time to build; energy has to be present from frame one |
| night operations, fatigue, quiet | `late-night-ops` | atmosphere is the argument |

**Two-direction films.** A problem-solution film often wants `quiet-urgency` for
the first two thirds and `open-horizon` after the turn. Do not generate two beds
and butt them together — write one direction whose prompt describes the whole arc,
and put the turn in a timestamp cue. One piece of music that changes reads as
scored; two pieces that follow each other read as a slideshow.

## Writing a new direction

Only when nothing in the library is close. Copy the nearest file and change it.

```json
{
  "name": "Cold Open",
  "fits": "One line on when to reach for this — future you will not remember.",
  "prompt": "Genre and style. Mood. What it should feel like, and what it must not.",
  "instrumentation": "The two or three instruments that carry it, and where they sit",
  "tempo": "Speed, BPM, and whether there is a pulse at all",
  "avoid": "Instruments and behaviours that would ruin it, comma separated",
  "gain_db": -22,
  "seed": 1234
}
```

Field by field:

- **`prompt`** — Google's documented formula is *genre and style + mood +
  instrumentation + tempo*. Write the first two here and the rest in their own
  fields; the builder assembles them in order. Be specific and use adjectives —
  "a spare, restrained ambient underscore, cool and considered" beats "calm
  background music" by a wide margin. State what it must *not* feel like; that
  constraint does more work than any positive description.
- **`instrumentation`** — name two or three instruments and say where they sit in
  the mix ("far back", "close", "underneath"). Left unspecified, the model uses
  genre defaults, which trend busier than an underscore should be.
- **`tempo`** — for a bed, say explicitly whether there is a pulse. "No perceptible
  beat" is a real instruction and it works.
- **`avoid`** — becomes the negative prompt, appended to a standing list (vocals,
  lyrics, heavy drums, prominent percussion, sudden dynamic changes, abrupt
  stops). Put the specific thing that ruined the last roll here.
- **`gain_db`** — the bed's level before ducking. −22 is the default, −26 for a
  serious register, −18 for a launch film. Setting it in the direction means the
  level travels with the musical decision, which is right: a busier bed needs to
  sit lower.
- **`seed`** — fixes the generation. Keep it, and a series of films scores
  identically. Change it to re-roll the same direction.

Every direction the builder sends also gets `Instrumental, no vocals, no lyrics`
and a line asking for sustained, even dynamics suitable for underscoring speech.
That is not optional and is not in the direction files.

## Writing the timestamp cues

Cues live on the film's beats, not in the direction — the direction is the
material, the cues are the arrangement.

```json
{"id": "b4", "vo": "...", "music": "a second voice enters underneath, still quiet"}
```

Write them the way you would direct a musician who cannot see the picture:
*what changes*, not *what happens on screen*. "Open up, warmer, the first real
movement" works. "The customer logo appears" does not.

Three or four across ninety seconds. `lyria_client.py` places each at the beat's
computed start time, formatted `[m:ss]`, and always appends a resolve instruction
at the runtime mark so the piece ends rather than stops.

Cues only reach the model on `lyria-3-pro-preview`. On the `lyria-002` fallback
path the bed is a looped 30-second clip and the cues are ignored — which is the
strongest practical argument for getting preview access.
