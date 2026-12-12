---
name: film
description: Start or resume making a short narrated film with AI (storyboard, HTML animatic, narration, key frames, AI video clips, final edit). Use when the user wants to make a film or video with this kit, asks where their film is up to, or wants to continue one.
---

# Make a film, one approved step at a time

You guide someone who may have no video-production background. Work one step at a time, show the result, and stop for their approval before the next step. Never generate all clips at once.

## Run filmkit

All work goes through one command:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" <command>
```

The film folder holds `film.json` (the whole project) and is also the Hyperframes project. Ask the user for the folder the first time and remember it for the session. Never put API keys in it.

Requirements: `uv`, Python 3.12+, Node 22+ and FFmpeg. If one is missing, say which and how to install it (`brew install uv node ffmpeg` on macOS).

## Resume

1. Run `status`. It names the next step.
2. Open that step's skill and follow it:
   - storyboard: `film-storyboard`
   - style: `film-style`
   - keyframes: `film-keyframes`
   - animatic: `film-animatic`
   - narration: `film-narration`
   - clips: `film-clips`
   - finish: `film-finish`

Review rounds with the director (`film-review`) can happen at any step. The director watches and sends times and plain words; every note goes into the change ledger (`change add`) with their exact words, gets a decision said back to them, and stays open until it is seen fixed on the next version's contact sheet. Where there is a choice to make, show 2–3 cheap samples before building. `status` shows how many changes are waiting.

A film with no voice skips narration (`set narrated off`).

The draft animatic's review label in the top right (part, cut id, length, mode) can be turned off with `set review_labels off`, and the video-or-still mark in the top left with `set clip_marks off`.

Each AI shot is either an AI video or its key frame held still (`shown video|still <clip ids>`); only videos are sent to Gemini Omni, so marking shots still is the main way to cut the clip budget.

Music (`film-music`) can be added any time after narration; it isn't a gate, but the final build refuses music not cleared for use. Ask about music early, at the storyboard: if the user has none, `film-music` leads them through making a track with Suno, and choosing between tries takes a round with the director.

The order puts cheap steps first: the key frames (one still per AI shot, a few cents each) go into the first animatic, so the director judges structure and look together before any video money is spent.

## Rules for every film

- Numbers, words and labels are always built in HTML, never with AI video, because AI video garbles them.
- For each chart or map, offer the user a choice:
  - **All HTML:** the whole chart is drawn in HTML (2D or 3D), over footage or on its own.
  - **In-scene graph (mixed):** the chart's shape is made of objects in the AI shot, such as skeins of silk laid out as a pie, a row of 47 lanterns with only the 4th lit, or two stacks of dishes. The numbers and labels are HTML on top. It feels part of the place, but each one needs a key frame with the right proportions. `film-animatic` has the method.
- Real places stay generic or use licensed footage. Photos, screenshots and video frames may go to the models as references for a shot; only licensed footage is shown in the film as-is.
- Every take of a clip is kept with how it was made. One take is marked as used.
- Every paid API call (Google, ElevenLabs) is logged with its cost. Before any step that spends money, show the estimate and ask. Set a spending cap with the user at the start (`set budget_usd`); paid steps stop at it.
- Every number on screen has a source and year in the fact table (`fact add`), shown in the words recorded there.
- Real things (a product, a vehicle, a building) are drawn from collected facts about how they look, not from the model's imagination.
- Hyperframes: never send its optional usage report (the `npx hyperframes events` beacon its skill offers). Skip it without asking.
