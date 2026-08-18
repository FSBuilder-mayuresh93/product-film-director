# Deliverables

What comes out of `out/`, in what shape, and what to hand over with it.

## The master

One file, and everything else is derived from it.

```
out/film.mp4     H.264 · yuv420p · 1920×1080 · CRF 19 · +faststart · AAC 192k
```

`yuv420p` is not optional — 4:4:4 or 4:2:2 output plays black in Quicktime, in
PowerPoint and in half the browsers. `+faststart` moves the index to the head of
the file so it streams instead of downloading first. Both are already in
`assemble.py`; the reason they are written down is that people "optimise" them out.

CRF 19 is the right trade for a 90-second film: visually transparent, and a
90-second 1080p master lands around 40–90 MB depending on how much motion is in
it. If it needs to go under 25 MB for an email or a Teams upload, CRF 23 gets
there and the difference is not visible on a laptop.

## Cutdowns

| target | command | when |
|---|---|---|
| 9:16 vertical | `assemble.py --vertical` | LinkedIn, mobile-first, event screens |
| burned captions | `assemble.py --burn-captions` | any autoplay-muted surface |
| under 25 MB | `--crf 23` | email, Teams, Slack upload limits |

The vertical cut is a real cut, not a crop — the assembler pads to 1080×1920 with
the film centred, so nothing is lost off the sides. It reads well because the
graphics were built at 1920×1080 and scale down cleanly; footage that relied on
detail at the frame edges will not survive, which is one more reason to compose
`veo` shots centrally.

**Captions burn in for social, and ship as a sidecar everywhere else.** Most
professional viewers watch with sound on and resent burned text; most social
viewers have sound off and will not unmute. Give both.

## What ships alongside the film

```
out/film.mp4              the master
out/film-vertical.mp4     if asked for
out/captions.srt          sidecar — YouTube, Vimeo, players, accessibility
script.json               the voiceover, as written
shotlist.json             the film's source of truth
shots/render-report.json  what was generated, with prompts and seeds
```

`captions.srt` is the accessibility deliverable and also the thing that makes the
film searchable once it is on an internal platform. It comes free from
`narrate.py` — there is no reason to skip it.

**`shotlist.json` plus `render-report.json` is the film's negative.** With them,
any shot can be re-rolled to the same look next quarter, the whole film can be
re-cut with new numbers, and a colleague can extend it without starting over.
Without them there is an mp4 and nothing else. Hand them over.

## Versions

Never overwrite an approved cut. `film.mp4`, then `film-v2.mp4` — people share
links, and a link that silently changes content is worse than a second file.

Keep `shots/rejected/`. It is small, and twice in a typical film the take that
was wrong for one beat is exactly right for another.

## Platform notes

**YouTube** wants −14 LUFS; the default −16 will be quietly turned down by their
normaliser, which is fine, or re-run with the louder target if it is a
YouTube-first release. Upload the `.srt` rather than burning in.

**LinkedIn** autoplays muted and crops aggressively in feed. Vertical plus burned
captions, or accept that most of the audience sees a silent 1:1 crop of a 16:9
film.

**Internal players** (SharePoint, Confluence, Notion, Guru) take the default
master unmodified. Check the size limit before uploading — several cap at 100 MB.

**Conference and event screens** are usually 16:9 and often badly colour-managed.
Export at CRF 17 and test on the actual screen if it matters; venue projectors
crush blacks, and a film graded dark will lose its shadow detail entirely.

**Slack and Teams** transcode anything over their limit into something ugly. Send
the link, not the file.

## The handover note

Two or three sentences with the file, not a document:

> Here's the film — 92 seconds, 1080p. Captions are in the `.srt` alongside if
> your player wants them. `shotlist.json` and `render-report.json` are the source;
> keep them and any shot can be re-rolled or the whole thing re-cut with new
> numbers without starting over.

## Before you call it done

- [ ] Plays in a browser and in Quicktime — not just in ffplay
- [ ] `ffprobe` shows the expected duration, 1920×1080, `yuv420p`, and an audio stream
- [ ] `volumedetect` max at or below −1.0 dB
- [ ] Watched start to finish, once, with sound, without stopping
- [ ] Watched once more with sound off — does the picture still carry the argument?
- [ ] Last frame holds long enough to read, and does not cut to black mid-word
- [ ] Every claim in the voiceover is one the user can stand behind

The two watch-throughs are the ones people skip, and they are the ones that catch
what the checklist cannot.
