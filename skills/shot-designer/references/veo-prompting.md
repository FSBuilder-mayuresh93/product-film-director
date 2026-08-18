# Veo prompting for corporate and technical films

## The grammar

Every prompt, same order, one sentence per clause group:

```
[subject + setting] · [one action] · [camera: move, framing, lens] ·
[light + time] · [mood]
```

Then `look.prompt_suffix` is appended automatically. Do not restate the suffix.

Why the order matters: Veo weights the beginning of the prompt most heavily. Put
the thing that must be right first. If the shot is about a room, lead with the
room; if it is about a person, lead with the person.

## Camera language it actually understands

Say the move. Left unsaid, the model chooses something busy.

**Moves** — `locked-off` / `static` · `slow dolly in` · `slow dolly out` ·
`slow push in` · `gentle handheld drift` · `slow pan left` · `crane down` ·
`tracking alongside` · `orbit slowly around` · `rack focus from X to Y`

**Framing** — `extreme wide` · `wide` · `medium wide` · `medium` · `medium close` ·
`close-up` · `over the shoulder` · `low angle` · `high angle` · `top-down`

**Lens** — `18mm` (wide, distorted) · `35mm` (natural) · `50mm` (neutral) ·
`85mm` (compressed, portrait) · `anamorphic` (widescreen flare, oval bokeh) ·
`macro`

**Speed** — `slow motion` · `real time` · `timelapse` · `hyperlapse`

For corporate work, the useful default is **slow, deliberate, and one move only**.
Energy comes from the cutting, not from the camera.

## Light does the emotional work

Change the light, not the adjectives. "Melancholy" produces nothing; "single desk
lamp in an otherwise dark floor, pre-dawn blue through the window" produces
melancholy.

**Vocabulary that lands** — `pre-dawn blue` · `golden hour, low sun` ·
`overcast north light` · `single practical lamp` · `hard cyan monitor spill` ·
`sodium streetlight through blinds` · `cold fluorescent overhead` ·
`volumetric haze in a light beam` · `silhouette against a bright window` ·
`rim light from behind`

## Twelve prompts for technical subjects

Each is a complete shot. Drop the suffix in and they are ready.

**1 · The 3 a.m. incident**
> A lone network engineer at a standing desk on a dark open-plan floor, lit by
> three monitors and one desk lamp; she leans back and rubs her eyes. Slow dolly-in
> from behind her shoulder, medium wide, 35mm. Pre-dawn blue through floor-to-
> ceiling windows, hard cyan spill from the screens. Exhausted, quiet, no drama.

**2 · Alert storm, abstract**
> Hundreds of small amber points of light appearing rapidly across a dark
> reflective surface, multiplying outward until the surface is crowded. Locked-off,
> top-down, 50mm macro. Single low-angle key, deep shadow. Overwhelming, cold.

**3 · The ops floor going quiet**
> A large network operations centre with rows of empty desks and a wall of dim
> screens; the room is still. Very slow dolly forward down the centre aisle, wide,
> 35mm anamorphic. Blue ambient with one warm lamp at the far end. Calm, resolved,
> almost reverent.

**4 · The pager**
> A phone face-down on a bedside table in a dark room begins to vibrate, screen
> glow spilling onto the wood. Locked-off, close-up, 85mm shallow. Only the phone's
> own light. Intrusive, unwelcome.

**5 · Scale, infrastructure**
> A single aisle of a datacentre receding into darkness, thousands of small status
> lights breathing in and out of sync. Slow tracking shot down the aisle, wide,
> 18mm. Cold blue-green ambient, no practical light source visible. Vast,
> indifferent.

**6 · Decision, human**
> Two people standing at a glass wall in a quiet office, looking out, one turning
> to the other to speak. Locked-off, medium wide from behind, 50mm. Overcast north
> light through the glass, soft and flat. Considered, serious, unhurried.

**7 · Handover / trust**
> A pair of hands setting down a single key on a clean steel surface and
> withdrawing. Locked-off, macro close, 100mm. Single hard key light from camera
> left, black background. Deliberate, consequential.

**8 · Time passing over work**
> An empty meeting room with afternoon light crossing the table and moving up the
> wall. Locked-off, wide, 35mm. Natural sun in timelapse, shadows lengthening.
> Patient, elegiac.

**9 · Complexity, abstract**
> A dense tangle of translucent filaments suspended in dark space, slowly rotating,
> individual strands catching light as they turn. Slow orbit, medium, 85mm. Single
> raking side light, heavy falloff. Intricate, unresolved.

**10 · Resolution, abstract**
> The same tangle of filaments settling and aligning into ordered parallel lines,
> the movement finishing calmly. Slow orbit continuing, medium, 85mm. Light warming
> slightly as it settles. Relief, order.

**11 · The city at 4 a.m.**
> A city skyline seen from high inside a dark office, a few windows lit, streets
> empty below. Locked-off, extreme wide, 35mm. Pre-dawn blue with warm sodium
> street points. Isolated, awake when nobody else is.

**12 · Beginning**
> A person walking into an empty office at dawn and setting a coffee down on a
> desk, seen from across the floor. Gentle handheld drift, wide, 35mm. Low warm sun
> through blinds, long shadows. Fresh, quiet, hopeful.

Note what none of them contain: text, screens with readable content, logos, named
people, crowds, or two actions.

## The negative prompt

Global, on every shot:

```
text, letters, words, numbers, logos, watermark, subtitles, captions, signage,
user interface, dashboard, charts, diagrams, distorted hands, extra fingers,
deformed faces, morphing objects, warping geometry, fast cuts, jump cut, zoom
punch, cartoon, anime, 3d render, video game, stock footage look, oversaturated
```

Add per-shot only when a specific failure recurs. A negative prompt that lists
fifty things dilutes every entry in it.

## Failure catalogue

| what you see | why | the one change |
|---|---|---|
| Garbled text on a screen or sign | any screen/sign in the prompt invites it | remove the object entirely; "screen glow", "unreadable reflection" |
| Melted logo | brand or product named | never name a brand; describe generically |
| Hands with wrong fingers | close-up hands remain fragile | frame wider, or crop hands out of the description |
| Person changes identity mid-shot | over-specified appearance | describe role and posture, not features |
| Nothing happens after 2s | action completes instantly | describe a slower action, or move the camera instead |
| Camera reverses direction | two moves implied | one move, stated once |
| Feels like a stock library | generic subject, generic light | make the light specific and unusual |
| Shot 3 doesn't match shot 2 | no shared reference | add `look.reference_images`, verify the suffix applied |
| Last second falls apart | very common | generate 8s, trim the tail in the edit |
| Too busy to read | too many subjects | remove one; slow the camera |
| Safety-filtered | a described individual, a real brand, medical or violent reading | make the subject abstract: "a lone engineer" |

## Continuity, ranked by strength

1. **`reference_images`** (≤3, `type: "style"`) on every shot. Nothing else comes
   close. Generate or pick one frame that defines the film and reference it
   everywhere.
2. **Identical `prompt_suffix`** on every shot, never varied.
3. **`image` / `last_frame`** to hand shots into each other — set the first frame
   of a `veo` shot to the last frame of the graphic before it and the join
   disappears.
4. **`extend_from`** to continue a take you already approved.
5. **`seed`** — pin a look, then vary the prompt slightly around it.
6. **`look.grade`** at edit time, which pulls everything into one skin regardless.

## Practical economics

- Generate **8 seconds** even when the beat is 5. Trimming is free.
- Explore on **Fast**; re-render only the shots that carry the film at standard.
- **`samples: 2`** on the opening and closing shots. `1` everywhere else.
- Change **one thing** per re-roll. Three changes teach you nothing.
- After two failed rolls, **rebuild the shot as `motion`**. That is a correct
  decision, and it is faster than a third roll.
