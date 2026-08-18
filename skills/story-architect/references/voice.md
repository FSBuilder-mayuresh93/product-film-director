# Writing lines that get spoken

Prose read silently and prose read aloud are different crafts. Everything here is
about the second one.

## The test

Read every line out loud. Not in your head — out loud. If you run out of breath,
stumble on a cluster of consonants, or have to re-read a clause to know where it
attaches, the line fails. This single test catches more problems than every rule
below.

## Length and rhythm

Comfortable narration is **2.3–2.6 words per second**. `narrate.py` prints the
actual rate per beat; above 2.8 the audience stops following, and no amount of
"but it's clear" changes that.

At 2.5 w/s, and allowing for the silence around each line:

| runtime | words of VO | beats |
|---|---|---|
| 30s | ~65 | 3–4 |
| 60s | ~135 | 5–6 |
| 90s | ~200 | 7–8 |
| 120s | ~270 | 9–11 |

That is far less than anyone expects. **The fix for too many words is fewer
beats, not faster delivery.**

Vary sentence length deliberately. Long, long, short. The short sentence is where
you put the thing you want remembered:

> "We have monitoring, ticketing and runbooks, each doing exactly what it was
> bought to do. What we do not have is anything that connects them. That is the
> gap."

## Strike on sight

These phrases cost credibility with a senior audience, every time:

*we're excited to announce · in today's fast-paced world · seamlessly · leverage
(as a verb) · unlock · revolutionise · game-changing · best-in-class ·
next-generation · empower · robust · holistic · at the end of the day · journey
(unless someone is travelling) · solution (say what it is) · innovative ·
cutting-edge · transform (as a promise) · drive value · synergy · turnkey*

The reason is not stylistic. Each of these is a claim with no content, and an
executive audience has heard all of them from every vendor. Using them puts your
film in the same bucket.

## Rewrites

**Vague → concrete**

> ✗ Our solution leverages AI to seamlessly transform IT operations.
> ✓ One system watches every alert, works out which ones are the same failure, and
>   fixes the ones it is allowed to fix.

**Feature → consequence**

> ✗ NEO includes a policy engine with role-based access control and dual
>   authorisation.
> ✓ Nothing runs unless a policy allows it. The risky things need two keys.

**Abstract cost → felt cost**

> ✗ Operational inefficiency creates significant organisational overhead.
> ✓ Last quarter, four engineers spent a third of their time on work a script
>   could have done.

**Unbreathable → breathable**

> ✗ By consolidating observability, ticketing and automation into a single
>   governed control plane, organisations can reduce mean time to resolution while
>   simultaneously improving auditability and compliance posture.
> ✓ One governed layer over the tools we already run. Faster to resolve. And every
>   action attributable to a policy.

## Numbers

- **Spell them out**: "twenty to thirty percent", not "20–30%". The synthesiser
  reads digits unreliably and a real reader will pause at them anyway.
- **One number per sentence.** Two numbers in a line and the audience holds
  neither.
- **Say what the number means, not what it is** — especially if it is also on
  screen. Screen: *−28% MTTR*. Voice: "Incidents close faster than they used to,
  by about a quarter."
- **Round.** "About a third" is remembered; "31.7%" is not, and invites a
  challenge you did not want.

## Initialisms

Space anything meant to be read as letters, so TTS says the letters:

`A P I` · `I T` · `S L A` · `S R E` · `C I C D` · `A P M`

Leave anything said as a word alone: `SaaS`, `NEO`, `Jira`, `Kubernetes`.

Check the whole script for these before synthesising — one unspaced `API` in the
middle of a good take is the most common re-render.

## Punctuation is timing

For a spoken script, punctuation marks breath, not grammar.

- **Comma** — a short beat. Use them more than you would in prose.
- **Full stop** — a real stop. Use them instead of conjunctions.
- **No em-dashes, no parentheses, no semicolons.** None survive being spoken; they
  become either nothing or an awkward pause.
- **No questions unless you answer them immediately.** A rhetorical question
  hanging over a cut sounds like uncertainty.

## The first line and the last line

**The first line** earns the next ten seconds. No throat-clearing, no "in this
video", no company history. Start with something specific and true:

> ✓ "At three in the morning, one failure becomes a hundred alerts."
> ✗ "IT operations has never been more complex."

**The last line** is the one sentence — the thing that would survive if the
audience forgot everything else. Say it plainly, once, and stop. Do not add a
summary after it. Do not add a thank-you. The film ends on the idea.

> ✓ "Quiet, governed, automated operations. That is what this is for."

## What the voice never does

- **Never describes what is on screen.** If the graphic shows the architecture, the
  voice says why it matters.
- **Never reads a list.** Three items said aloud in a row is a sound the audience
  tunes out. Give each its own beat, or pick one.
- **Never apologises or hedges.** "We think", "we believe", "hopefully" — cut them
  all. State it, or do not say it.
