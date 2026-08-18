# Failure catalogue

What goes wrong in generated footage, what causes it, and the single change that
fixes it. Change one thing per re-roll — three changes at once teach you nothing
about which one mattered.

---

## Fatal — never ships

### Text, letters, numbers, signage
The most common failure and the least forgivable. Anything with characters in it
will be *almost* readable, which draws the eye and reads as broken.

**Cause:** any prompt mentioning a screen, monitor, sign, whiteboard, label,
document or badge. Sometimes it appears unprompted in office settings.
**Fix:** remove the object from the prompt entirely. Replace with `screen glow`,
`unreadable data reflected in glass`, `blank surface`. Keep `text, letters, words,
numbers, signage, logos, watermark` in the global negative.
**If the audience must read it, it was never a `veo` shot.** Rebuild as `motion`.

### Melted logos, brands, real people
**Cause:** naming a brand, product or person, or a setting that implies one (an
Apple Store, a football stadium).
**Fix:** never name. Describe generically — "a laptop", "a modern office", "an
engineer".

### Hands and fingers
Close-up hands remain the most fragile thing in generated video.
**Fix:** frame wider so hands are not the subject, or remove them from the
description. If the shot genuinely needs hands, keep them still and partially out
of frame — "a hand resting at the edge of the desk" survives; "hands typing
quickly" does not.

### Identity shift
A face that is subtly a different person by the end of the clip.
**Cause:** over-specified appearance ("a woman in her thirties with shoulder-length
brown hair and glasses") gives the model more to drift on.
**Fix:** describe role and posture, not features. "A lone engineer, seen from
behind." Backs of heads and silhouettes are reliable; faces held for eight seconds
are not.

### Morphing geometry
An object that gains a leg, melts, or changes proportion across the clip.
**Cause:** complex rigid objects (chairs, bicycles, machinery, staircases) under a
moving camera.
**Fix:** simplify the scene, slow the camera, or lock it off. Rigid geometry plus
camera movement is the hardest combination for the model.

### Camera reversal or stutter
The move starts, stops, and goes back.
**Cause:** two moves implied — "pans across the room and pushes in", or a camera
move fighting a subject action.
**Fix:** one move, stated once. Move the camera *or* the subject, not both.

---

## Serious — usually a re-roll

### Dead after two seconds
The action completes immediately and six seconds of nothing follow.
**Fix:** describe a slower action ("slowly sets down" rather than "sets down"), or
drop the subject action entirely and let a slow camera move carry the shot. A
locked-off shot of light changing holds eight seconds better than a person doing
something brief.

### Continuity break
Shot 5 is a different world from shot 4 — different light, lens, palette, era.
**Fix, in order:** confirm `look.prompt_suffix` was actually applied (the client
appends it — check the rendered prompt in `render-report.json`); add
`look.reference_images` if missing; take a frame from an approved shot and use it
as a reference image everywhere after.

### Too busy
Three subjects, a moving camera and a complicated background. Unreadable at the
four seconds it is actually on screen.
**Fix:** remove one subject. Slow or lock the camera. A shot on screen for four
seconds can carry exactly one idea.

### Wrong emotional register
Technically fine, but cheerful footage under a stakes line kills the beat.
**Fix:** change the light, not the adjectives. Adjectives like "melancholy" do
almost nothing; "single desk lamp on an otherwise dark floor, pre-dawn blue through
the window" does all of it.

### The last second falls apart
Extremely common — the final frames drift, blur or break.
**Fix:** this is why you generate 8s for a 5s beat. Set `in` and a shorter
`duration` and keep the take. Free, and it works more often than re-rolling.

### Stock-footage look
Generic subject, generic light, generic smiling people.
**Fix:** make the light specific and slightly unusual, and make the subject
particular rather than representative. "A team collaborating" is stock; "two people
at a glass wall, one turning to speak" is a shot.

---

## Acceptable — note and move on

- Slight corner softness
- A minor physics oddity nobody watching once will notice
- Background detail that does not survive a pause
- Not the shot you imagined, but it serves the beat

**The bar is: does it serve the beat, at the length it is actually on screen.**
Not: is it the shot in my head. Chasing the imagined shot is how a budget
disappears with nothing cut.

---

## Not worth fixing

Three things where re-rolling is a bad trade. Design around them instead.

**Readable anything.** No amount of prompting produces reliable text. Rebuild as
`motion`.

**A specific person's face across multiple shots.** Reference images help and do
not solve it. Shoot the character from behind, in silhouette, or in fragments —
which is usually the better shot anyway.

**Precise choreography** — "she picks up the phone, reads it, and puts it down".
Three actions in eight seconds will not land. Cut it into separate shots, or pick
the one action that matters.

---

## Re-roll decision table

| symptom | the one change |
|---|---|
| hallucinated text/UI | remove every screen and sign from the prompt |
| melted logo | stop naming brands |
| hands wrong | frame wider or crop them out |
| identity drift | describe role, not features; shoot from behind |
| morphing objects | simplify the scene or lock the camera |
| camera reverses | one move, stated once |
| dead after 2s | slower action, or camera move instead of subject action |
| continuity break | check the suffix applied; add reference images |
| too busy | remove one subject |
| wrong mood | change the light |
| tail falls apart | trim it — set `in` and a shorter `duration` |
| stock look | specific light, particular subject |
| safety filtered | abstract the subject; drop named people and brands |

**Two failed rolls means it was never a `veo` shot.** Rebuild it as `motion` or
`still`. That is a correct decision and faster than a third roll.
