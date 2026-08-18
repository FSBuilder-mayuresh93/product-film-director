# Project layout and the file contract

Everything is driven by one file. Understand `shotlist.json` and the rest follows.

## Directories

```
film/
├── shotlist.json          the contract; every stage reads and writes it
├── script.json            beats + VO text (story-architect → narrate.py)
├── source/                deck, docs, brand assets, rendered slides, style refs
├── graphics/              html/svg sources for motion shots
├── shots/                 rendered clips, named by shot id: 03.mp4
│   └── rejected/          takes that did not make it, kept on purpose
├── audio/                 vo.wav, captions.srt, timing.json, bed.wav, auditions/
├── qc/                    contact sheets
└── out/                   film.mp4, film-9x16.mp4, cutdowns
```

Shots are named by id, so `shots/03.mp4` is found automatically for shot `03` with
no `file` field. Set `file` explicitly only when the media lives elsewhere.

## Who writes what

| stage | reads | writes |
|---|---|---|
| story-architect | source material | `script.json`, `shotlist.beats` |
| shot-designer | `beats` | `shotlist.look`, `shotlist.shots`, `graphics/` |
| motion_render.py | `graphics/` | `shots/*.mp4` for `motion` shots |
| narrate.py | `script.json` | `audio/*`, each shot's `duration`, `audio`, `captions` |
| lyria_client.py | `beats[].music`, shot `duration`s | `audio/bed.wav`, `audio.music*` |
| veo_client.py | `shots[]` where kind=veo | `shots/*.mp4`, `render` blocks, `render-report.json` |
| contact_sheet.py | `shots/` | `qc/*.png` |
| shot-review | `qc/` | each shot's `status`, `notes` |
| assemble.py | everything | `out/*.mp4` |

The full field reference is `${CLAUDE_PLUGIN_ROOT}/scripts/shotlist.schema.json`.
Read it before writing a shot list by hand.

## A minimal working shotlist

```json
{
  "title": "NEO — CIO track",
  "audience": "CIO / CTO",
  "runtime_target": 90,
  "fps": 30,
  "resolution": [1920, 1080],
  "look": {
    "prompt_suffix": "shot on 35mm anamorphic, shallow depth of field, cool teal-slate palette with one warm practical, soft haze, slow deliberate camera, muted grade, cinematic corporate documentary",
    "negative_prompt": "text, letters, logos, watermark, subtitles, user interface, charts, distorted hands, morphing",
    "grade": "eq=saturation=0.94:contrast=1.05"
  },
  "beats": [
    {"id": "01", "function": "hook", "vo": "I T operations today runs on people absorbing complexity.",
     "on_screen": "one engineer alone at 3 a.m., the room dark around them", "source": "slide 27"}
  ],
  "shots": [
    {"id": "01", "kind": "veo", "beat": "01", "duration_seconds": 8, "transition": "cut",
     "prompt": "A lone network engineer at a standing desk in a dark open-plan office, lit by three monitors and one desk lamp; she leans back and rubs her eyes. Slow dolly-in from behind her shoulder, medium wide, 35mm. Pre-dawn blue through the window."}
  ],
  "audio": {"lead": 0.55, "tail": 0.95}
}
```

`duration` is deliberately absent — `narrate.py --align-shotlist` fills it from the
VO. Set it by hand only for shots with no line under them.

## Resuming

The pipeline never redoes finished work:

- `veo_client.py batch` skips any shot with an existing file unless `--force`.
- `narrate.py --align-shotlist` re-times the entire film from the script without
  touching a frame. Rewriting a line costs one command and no money.
- `assemble.py` reads the current state of everything, so re-cutting is seconds.

Practical consequence: **iterate on the edit far more than feels necessary, and
regenerate only what the picture demands.** The expensive step is the only one
that is properly cached.

## Re-cuts and variants

To make a second audience's version, copy `shotlist.json` and `script.json`,
rewrite the beats that change, and re-run narrate + assemble. Shots are shared —
the `shots/` directory is reused across cuts, so a second version of a film usually
costs a handful of new shots rather than a new film.

To make a 30-second cutdown, set `"disabled": true` on the beats that go. Keep
them in the file: the record of what was cut and why is worth more than the tidier
JSON.
