---
name: film-clips
description: Turn each approved key frame into a short AI video clip with Gemini Omni, starting with 2–3 test clips, then the rest in batches by part with the cost shown first. Use after the key frames are approved, to test motion on a few shots, to remake a clip, or to choose which take a clip uses.
---

# Step 6: Video clips

The main cost: about $0.07 per second at 720p ($0.023 at 360p, $0.104 at 1080p). Output: `clips/<clip id>/take-NNN.mp4`. Each take starts from the clip's key frame and moves as its motion prompt says, with the film's look and avoid list around it.

Needs the `GEMINI_API_KEY` environment variable (see the Google Cloud setup guide). Each call waits until the clip is done (often a minute or more).

## Handles: every take is longer than its cut

Every take has a **1-second handle at the start and at the end** (a 6 s clip is made as 8 s), so a cut can be lengthened a little or its in and out points moved in the edit without making the clip again. The animatic skips the start handle. Omni makes 3–15 s, so a 14 s clip gets half a second at each end, a 15 s clip none, and a 2 s clip (the shortest a cut may hold) is made as 4 s. Mention this when you show the estimate.

## 0. Which shots move

Not every AI shot needs a video. Each AI clip is shown either as an **AI video** (a take made from its key frame) or as a **still** (the key frame itself, held with a slow push-in, which costs nothing more). New clips are videos. Decide this with the director at the animatic step, looking at each key frame, before estimating:

- **Video** when the movement is the information or the feeling: work being done (hands, tools, machines, a process), fire, sparks, water, a train or boat moving, clouds, something turning or flowing.
- **Still** when the picture is a place, a building, people sitting or standing, a table or product layout, or a short insert; and usually when a 3D number or long text sits on top, since motion underneath competes with reading it.

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" shown still 3-1-2 5-15-1
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" shown video 3-1-2
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" shown
```

The last line lists both groups. The choice is saved in `film.json` (each AI clip's `shown`), survives re-import, and shows on the storyboard page and, in the draft animatic, as a mark in the top left of each shot (`set clip_marks off` to hide it). `clip --part` and `--missing` skip stills, and naming a still is refused. A still that already has takes shows its key frame; the takes stay. A still needs no take for the film to finish.

## 1. Test 2–3 clips first

Pick 2–3 clips with different motion (for example a slow push in, water, people working). Show the estimate and ask before running:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" clip 1-1-1 1-2-1 --estimate
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" clip 1-1-1 1-2-1
```

Make every take at 720p (the default and the model's native size): an approved take is the final take. Use 360p (`--resolution 360p`) only for a quick motion test you will throw away, because asking again at another resolution makes a different clip, not the same one sharper. The film is laid out at 1920×1080 and the 720p takes are scaled up in the render, so don't regenerate them at 1080p. Watch the clips with the user. Fix one shot by rewording its motion prompt (`prompt <clip> --motion "..."`) and making it again; fix every shot by changing the look (`film-style`).

## 2. The rest, in batches by part

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" clip --part 1 --estimate
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" clip --part 1
```

`--missing` makes every video clip that has no take yet. A clip without a key frame is refused: make the key frame first. A failed clip doesn't stop the others and costs nothing.

## Takes

Making a clip again keeps every earlier take. A clip's first take is used; to use another:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" choose 1-1-1 take-002
```

Each run and each choice rebuilds the animatic. Run `cost` for the running total; every clip is logged in `costs.jsonl` as it lands.

## Use only the good part of a take

AI video often goes wrong partway through: a second train appears out of nowhere, a cloth jumps, something that was left out of the prompt walks in at the end. Watch each take to the end (or look at frames from its start, middle and end) before using it. If the start is good and the end isn't, don't remake it: play it from where it is good.

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" choose 2-9-1 take-001 --start 0
```

`--start` is the second in the take's file where the shot begins (by default a take plays its middle, skipping the 1 s handle). `check` flags a take that would run out before its slot ends (`take_too_short`); shorten the clip in the storyboard or pick a later start.

## Make AI shots sit with filmed footage

Generated video is cleaner and crisper than any camera, and next to filmed footage that is what gives it away. For an AI shot cut against real footage (or any CG-looking shot), soften it:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" take grade 3-4-1
```

It writes a softened copy of the take in use as a new take (a little blur, less saturation and contrast, lifted blacks, a soft glow on highlights, fine grain, a light vignette) and uses it. The original stays; `choose <clip> <old take>` goes back. Free. Judge it in the animatic next to the shots around it, not on its own.

## A spending cap

Set the most the film may spend, with the user, before the first paid step:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" set budget_usd 40
```

`keyframe`, `clip` and `narrate` then refuse any batch that would take the logged total (`cost`) past it, and say how much is left. Raise it only with the user's OK (`set budget_usd <amount>`, or `off`). The estimate-and-ask rule still applies under the cap.

## Takes made elsewhere

A video made outside filmkit (by another tool, or by a co-director's own pipeline) is added as a take, with how it was made:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" take add B-g25 "<path>/g25.mp4" \
  --source "Second cut, clip g25, made by the co-director" --use reference --start 0.5 \
  --model gemini-omni-1.2-flash --prompt-file "<path>/g25-prompt.txt" --cost-usd 0.56
```

- `--use reference` is for review only: `animatic --final` refuses a take marked reference while it is in use. Use `cleared` only when its rights are clear for the film (for example, it isn't a near-copy of someone else's video).
- `--start` is where in the file the clip begins (imported takes have no handles). `--rate` plays it slower or faster (0.5 is half speed, so 4 s of video fills 8 s; Hyperframes plays 0.1–10). Change either later with `choose <clip> <take> --start <seconds> --rate <speed>`.
- `--cost-usd` goes into `costs.jsonl` once (step `clip-import`), so the running total includes what the take cost to make.
- The file is copied to `clips/<clip id>/take-NNN.mp4`. It is used only if the clip has no take yet; pass `--choose` to use it anyway. A redrawn version is another `take add` on the same clip id, so the old take stays.
- `check` flags a take that runs out before its slot ends (`take_too_short`), and a figure that shows a clip through anything but its take in use or its key frame (`figure_media_not_in_use`).

## The same picture twice

Swapping a take or adding one made elsewhere can bring back a shot the film already uses, under another name. Before the animatic goes to the director, and again before the final render, run:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" lookalike
```

It samples 5 frames of each clip's take in use (or its key frame, for a still, or its footage) and lists pairs in different cuts that look like the same picture (0.76 and up). Replace one of each pair, or show it as a deliberate repeat to the director.

## Rules

- Never ask the model for text, numbers, maps or logos: those are HTML, laid over the clip.
- In-scene graph clips: lock the camera and ask for small motion only (a flame flickers, a hand sets down the last dish, steam rises). If the shape moves, the HTML numbers pinned on top no longer line up. Ask for the end state in the key frame, not for the video to build it: video models rarely change a level or count on request.
- Every motion prompt is sent with "One continuous shot from the first frame to the last, with no cuts." in front: video models like to cut between shots, and a cut inside a clip leaves no room to trim its ends. If a take still cuts, say so in its motion prompt (one subject, one camera move) and make it again.
- Omni also makes sound; the film keeps clips muted and uses its own music and narration.
