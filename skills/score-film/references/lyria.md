# Lyria on Vertex AI

## The models

| model | length | API | ~$/generation | what it is for |
|---|---|---|---|---|
| `lyria-3-pro-preview` | up to ~184s | `generateContent` | ~0.30 | **the default.** One continuous scored track, responds to timestamp cues |
| `lyria-3-clip-preview` | 30s | `generateContent` | ~0.06 | auditions — 30 seconds is exactly what you want to hear |
| `lyria-002` (Lyria 2) | 30s | `predict` | 0.06 | the fallback. GA, instrumental only, no allowlist |

Rates are indicative and move. Verify in your own console; override with `--rate`
or `$LYRIA_RATE`.

Lyria 3 is in **paid preview** and on Vertex AI may require the project to be
allowlisted. Rather than dying on a 403/404, the client walks a ladder:

```
lyria-3-pro-preview  →  lyria-3-clip-preview  →  lyria-002
   full scored track      30s, same family        30s, GA
```

The prompt is rebuilt at each rung — a 92-second cue list sent to a 30-second
model describes a piece it cannot write, which is worse than sending no structure
at all — and the model that actually answered is printed and written into
`audio.music_model`. `--no-fallback` fails loudly instead.

Lyria 3 Pro can produce vocals and accept image input. Neither is wanted here: a
bed with a vocal in it fights the voiceover and cannot be mixed around, which is
why `Instrumental, no vocals, no lyrics` is appended to every prompt and vocals
sit in the standing negative list.

## Endpoints

```
POST https://{LOCATION}-aiplatform.googleapis.com/v1/projects/{PROJECT}
     /locations/{LOCATION}/publishers/google/models/{MODEL}:generateContent
POST https://{LOCATION}-aiplatform.googleapis.com/v1/projects/{PROJECT}
     /locations/{LOCATION}/publishers/google/models/lyria-002:predict
```

Lyria 3, `generateContent`:

```json
{
  "contents": [{"role": "user", "parts": [{"text": "<prompt>"}]}],
  "generationConfig": {"responseModalities": ["AUDIO", "TEXT"], "seed": 4127}
}
```

Audio comes back as base64 in `candidates[].content.parts[].inlineData.data`,
alongside a text part describing the structure the model chose.

Lyria 2, `predict`:

```json
{
  "instances": [{
    "prompt": "<prompt>",
    "negative_prompt": "vocals, drums",
    "seed": 4127
  }],
  "parameters": {}
}
```

Audio comes back as base64 WAV in `predictions[].audioContent`, 48 kHz, exactly
30 seconds, instrumental. Note that on `lyria-002` **`seed` and `sample_count` are
mutually exclusive** — sending both is an error.

The client normalises both shapes, so nothing downstream needs to know which
model answered.

## Auth

Identical to `veo_client.py`; one token serves both. Resolution order:

1. `$GOOGLE_ACCESS_TOKEN`
2. `gcloud auth print-access-token`
3. `google.auth` application default credentials

```bash
export GOOGLE_CLOUD_PROJECT=your-project
export GOOGLE_ACCESS_TOKEN=$(gcloud auth print-access-token)   # ~1 hour
```

Requires the Vertex AI API enabled and `roles/aiplatform.user`. Nothing
long-lived is written to disk. In an ephemeral sandbox prefer the exported token.

## Prompting, in short

Google's documented structure is **genre and style + mood + instrumentation +
tempo and rhythm + vocal style + lyrics**. For an underscore, the last two
collapse to the single word *instrumental*.

What actually moves the result:

- **Adjectives, not nouns.** "A spare, restrained ambient underscore, cool and
  considered" produces something usable. "Calm background music" produces a stock
  cue.
- **Say what it must not be.** Negative constraints outperform positive ones for
  beds, because the failure mode is always *too much*, never too little.
- **State whether there is a pulse.** "No perceptible beat" is honoured.
- **Name where instruments sit** — "far back in the mix", "underneath". The model
  respects mix language and it is the difference between a bed and a track.
- **Timestamps for structure.** `[0:00]`, `[0:32]` cues work on Lyria 3 Pro and
  are the reason it is the default. Use three or four, at the argument's turns.

## Limits worth knowing

- **US English prompts.** Other languages degrade badly.
- **30-second floor on the clip models.** You cannot ask for 12 seconds; generate
  30 and fit.
- **~184 seconds on Pro.** Longer films get a looped bed; the client crossfades
  rather than butt-joining, but a 3-minute-plus film is better served by a
  direction with very little movement, which loops invisibly.
- **Every output carries a SynthID watermark** and C2PA metadata. Tell the user
  before generating if the film is going anywhere with provenance requirements.
- **Generation takes 30–90 seconds** for a Pro track. The client's HTTP timeout is
  600s; if a call hangs longer than that, something upstream is wrong.

## How the bed reaches the film

`lyria_client.py` writes `audio/bed.wav` as 48 kHz 24-bit PCM, exactly the film's
runtime, with the final `--resolve` seconds faded so the piece decays rather than
stopping. `--write-shotlist` then patches:

```json
"audio": {
  "vo": "audio/vo.wav",
  "music": "audio/bed.wav",
  "music_gain_db": -22,
  "music_direction": "Restrained Systems",
  "music_prompt": "…",
  "music_model": "lyria-3-pro-preview",
  "music_seed": 4127
}
```

`assemble.py` takes it from there: the bed is side-chain compressed against the
voiceover (`threshold=0.03:ratio=8:attack=20:release=400`), mixed, and the whole
programme normalised to −16 LUFS / −1.5 dBTP. Because the bed is written to exactly
the film's length, the assembler's loop does not engage and the ending you generated
is the ending that ships.

**The one way that breaks:** a shot with no `duration`. The scorer counts it as
zero; the assembler substitutes the clip's probed length, or 5s for a still. The
film then outruns the bed, `-stream_loop` engages, and your resolved fade lands
mid-film with the bed's opening bar playing over the last shot at full level. The
scorer prints a warning naming those shots — do not score past it. Run
`narrate.py --align-shotlist` first, which is what gives every shot a real
duration in the first place.

Storing the prompt (the one actually sent, which on the fallback path is not the
one built for Lyria 3 Pro), the negative prompt, model and seed in the shot list is
what makes a series of films sound like a series rather than eight unrelated videos.
