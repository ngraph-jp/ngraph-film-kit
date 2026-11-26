---
name: film-clips
description: Turn each approved key frame into a short AI video clip with Gemini Omni, starting with 2–3 test clips, then the rest in batches by part with the cost shown first. Use after the key frames are approved, to test motion on a few shots, to remake a clip, or to choose which take a clip uses.
---

# Step 4: Video clips

The main cost: about $0.07 per second at 720p ($0.023 at 360p, $0.104 at 1080p). Output: `clips/<clip id>/take-NNN.mp4`. Each take starts from the clip's key frame and moves as its motion prompt says, with the film's look and avoid list around it.

Needs the `GEMINI_API_KEY` environment variable (see the Google Cloud setup guide). Each call waits until the clip is done (often a minute or more).

## Handles: every take is longer than its cut

Every take has a **1-second handle at the start and at the end** (a 6 s clip is made as 8 s), so a cut can be lengthened a little or its in and out points moved in the edit without making the clip again. The animatic skips the start handle. Omni makes 3–15 s, so a 14 s clip gets half a second at each end, a 15 s clip none, and a 2 s clip (the shortest a cut may hold) is made as 4 s. Mention this when you show the estimate.

## 1. Test 2–3 clips first

Pick 2–3 clips with different motion (for example a slow push in, water, people working). Show the estimate and ask before running:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" clip 1-1-1 1-2-1 --estimate
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" clip 1-1-1 1-2-1
```

Make every take at 720p (the default and the model's native size): an approved take is the final take. Use 360p (`--resolution 360p`) only for a quick motion test you will throw away, because asking again at another resolution makes a different clip, not the same one sharper. For a 1080p film, upscale the approved 720p takes; don't regenerate them. Watch the clips with the user. Fix one shot by rewording its motion prompt (`prompt <clip> --motion "..."`) and making it again; fix every shot by changing the look (`film-style`).

## 2. The rest, in batches by part

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" clip --part 1 --estimate
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" clip --part 1
```

`--missing` makes every AI clip that has no take yet. A clip without a key frame is refused: make the key frame first. A failed clip doesn't stop the others and costs nothing.

## Takes

Making a clip again keeps every earlier take. A clip's first take is used; to use another:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" choose 1-1-1 take-002
```

Each run and each choice rebuilds the animatic. Run `cost` for the running total; every clip is logged in `costs.jsonl` as it lands.

## Rules

- Never ask the model for text, numbers, maps or logos: those are HTML, laid over the clip.
- Every motion prompt is sent with "One continuous shot from the first frame to the last, with no cuts." in front: video models like to cut between shots, and a cut inside a clip leaves no room to trim its ends. If a take still cuts, say so in its motion prompt (one subject, one camera move) and make it again.
- Omni also makes sound; the film keeps clips muted and uses its own music and narration.
