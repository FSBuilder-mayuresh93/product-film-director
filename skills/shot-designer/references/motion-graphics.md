# Motion shots — the ones that have to be right

Anything a viewer could check is built here, not generated: architecture, flows,
UI, metrics, names, timelines. An HTML page is stepped frame by frame in headless
Chromium and encoded, so the result is exact and repeatable.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/motion_render.py" \
  --html graphics/04-architecture.html --shotlist shotlist.json --shot 04 --outdir shots/
```

**Drive it from the shot list, and render after `narrate.py`.** Passing
`--shotlist/--shot` takes the duration, fps, resolution and push from the shot
itself *and adds the crossfade the shot has to fade up through* — a graphic
encoded to its bare `duration` comes up short at the join. `--duration` and
`--out` still work for one-off experiments, but a graphic rendered before the
voice exists is a graphic rendered to a guess.

## Two ways to control time

**`window.__seek(t)` — preferred.** You define it; it is called with seconds before
every frame. Deterministic by construction, and the only sane option for anything
data-driven.

```html
<script>
  const els = [...document.querySelectorAll('[data-in]')];
  window.__seek = (t) => {
    for (const el of els) {
      const start = +el.dataset.in;
      const p = Math.min(1, Math.max(0, (t - start) / 0.6));
      const e = 1 - Math.pow(1 - p, 3);              // ease-out cubic
      el.style.opacity   = e;
      el.style.transform = `translateY(${(1 - e) * 14}px)`;
    }
  };
</script>
```

**CSS / Web Animations — fallback.** If no `__seek` exists, every animation on the
page is paused and its `currentTime` set per frame. Plain `@keyframes` works
unchanged. Fine for simple reveals; awkward once anything depends on data.

Either way nothing is captured in real time, so a slow machine cannot drop frames
and two runs produce identical files.

## The harness

Start from this. It is a full 1920×1080 shot with staggered reveals.

```html
<!doctype html><meta charset="utf-8">
<style>
  :root {
    --bg:#0B1F2A; --ink:#F4F6F7; --dim:#7C97A3; --accent:#E8B04B; --line:#1C4E5C;
  }
  html,body { margin:0; width:1920px; height:1080px; background:var(--bg);
              overflow:hidden;
              font-family:Inter,-apple-system,"Segoe UI",Helvetica,sans-serif;
              color:var(--ink); -webkit-font-smoothing:antialiased; }
  .stage { position:absolute; inset:0; padding:120px 160px; box-sizing:border-box; }
  h1 { font-size:64px; font-weight:600; letter-spacing:-0.02em; margin:0 0 56px; }
  .row { display:flex; gap:32px; }
  .box { flex:1; border:2px solid var(--line); border-radius:14px; padding:36px;
         font-size:30px; line-height:1.35; opacity:0; }
  .box b { color:var(--accent); display:block; font-size:22px; letter-spacing:.12em;
           text-transform:uppercase; margin-bottom:14px; font-weight:600; }
</style>
<div class="stage">
  <h1 data-in="0.2">One governed layer</h1>
  <div class="row">
    <div class="box" data-in="0.9"><b>Sense</b>Every signal, one stream</div>
    <div class="box" data-in="1.4"><b>Decide</b>Policy before action</div>
    <div class="box" data-in="1.9"><b>Act</b>Scoped, logged, reversible</div>
  </div>
</div>
<script>
  const els = [...document.querySelectorAll('[data-in]')];
  window.__seek = (t) => {
    for (const el of els) {
      const p = Math.min(1, Math.max(0, (t - (+el.dataset.in)) / 0.7));
      const e = 1 - Math.pow(1 - p, 3);
      el.style.opacity = e;
      el.style.transform = `translateY(${(1 - e) * 16}px)`;
    }
  };
  window.__seek(0);
</script>
```

## Rules that keep graphics from looking like slides

- **Nothing appears all at once.** Stagger reveals 0.4–0.6s apart. The eye needs to
  be led, and a full frame arriving at once is a slide.
- **Ease out, never linear.** `1 - (1-p)³` for entrances. Linear motion reads as
  mechanical, which is exactly the deck feeling being avoided.
- **Move a little.** 12–20px of travel on an entrance. More than 30px is a
  transition; less than 8 is invisible.
- **Give the whole frame a slow drift.** `--push 1.04` on the render, so even a
  "static" graphic breathes.
- **Type is bigger than you think.** 30px minimum body at 1080p, 60px+ headings.
  If it would be uncomfortable on a phone, it is too small.
- **One idea per graphic.** If a viewer needs six seconds to parse it, they are not
  hearing the voiceover for six seconds.
- **Colours from the deck, not from taste.** Pull actual hex values from the source
  file so the film and the deck are visibly the same object.
- **Leave the last 0.8s still.** The shot needs to settle before it cuts.

## Matching the real deck

Two honest options, and one dishonest one.

**Rebuild the geometry in HTML.** More work, much better: real type rendering,
real animation, and you can restate the idea rather than transcribing the slide.
Pull the exact colours and the exact words from the source.

**Use the rendered slide as a `still`** with a slow push. Instant and truthful.
Right answer when the slide is already good and the beat is short.

**Screenshot the slide and animate boxes over it.** This is the dishonest one — it
looks like a slide with effects applied, which is the thing the user said they did
not want. Avoid.

To render slides from a deck:

```bash
soffice --headless --convert-to pdf deck.pptx --outdir source/
pdftoppm -png -r 144 source/deck.pdf source/slide
```

At 144 dpi a 16:9 slide comes out **1921×1080** — one pixel wide. The assembler
handles it, but if you composite by hand, crop to 1920 first.

## Bridging graphics into generated footage

The strongest continuity trick in the whole pipeline: render the last frame of a
motion shot as a PNG and feed it to the next `veo` shot as its first frame.

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/motion_render.py" \
  --html graphics/04.html --duration 6 --still-at 5.9 --out source/04-end.png
```

```json
{"id": "05", "kind": "veo", "image": "source/04-end.png",
 "prompt": "The same composition slowly dissolving into drifting particles of light, camera holding still, 50mm."}
```

The generated shot inherits your exact geometry, palette and framing, and the join
becomes invisible. The reverse also works — end a `veo` shot on a frame your next
graphic is built to start from, using `last_frame`.

## Quality

- `--crf 16` or lower. Graphics are flat and large-area; at 19+ gradients band
  visibly where photographic footage would be fine.
- `--scale 2` renders at 2× and downsamples, which noticeably cleans up type. Costs
  render time; worth it on any shot with a lot of text.
- Always confirm the output is exactly the master resolution and fps before it
  reaches the edit. A 1921-wide graphic in a 1920 timeline is a soft shot.
