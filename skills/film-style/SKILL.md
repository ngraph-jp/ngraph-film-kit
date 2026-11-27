---
name: film-style
description: Agree the film's shared look (one sentence on camera, light, palette, texture and realism, plus what must never appear) and write an image and a motion prompt for each AI shot. Use after the storyboard is imported and before any key frame is made, or when the user wants to change how the film looks.
---

# Step 2: Style and prompts

Free step. Output: `style` and per-clip `image_prompt` and `motion_prompt` in `film.json`. The look goes in front of every prompt and the avoid list at the end, so every shot matches.

## 1. Help the user find the look

Most people can't write this cold. Ask a few short questions, one at a time, and offer choices:

- **Feeling:** what should a viewer feel? (quiet and proud, energetic, warm, premium)
- **Season and light:** when and where? (winter morning, soft window light, golden hour)
- **Palette:** 3–4 colours, ideally from the subject's own materials (for example washi white, ink black, deep indigo, a touch of amber)
- **Camera and texture:** documentary or polished commercial; lens feel (shallow depth of field); film grain or clean digital
- **Realism:** photorealistic, painterly or animated
- **Never show:** text, letters, logos, real people's faces, recognisable real places, brand products

Then draft one sentence for the look and one short list for avoid, read them back, and adjust. Example:

- look: `Cinematic documentary still, Fukui Japan, winter, quiet natural light, muted palette of washi white, ink black and deep indigo with a touch of warm amber, shallow depth of field, 35mm film texture, photorealistic`
- avoid: `no text, no letters, no logos`

Always keep "no text, no letters, no logos" in avoid: on-screen words and numbers are added in HTML. For each chart or map in the storyboard, ask whether it should be all HTML or an in-scene graph (see `film` and `film-animatic`). If it's an in-scene graph, write that clip's image prompt as the graph made of objects.

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" style --look "<look>" --avoid "<avoid>"
```

## 2. Write the prompts

For each AI clip, write two prompts in English from the storyboard's visual description (`visual_en`, `visual_ja`):

- **image:** what the key frame shows, frozen at the most telling moment. Subject, setting, framing, light. One or two sentences.
- **motion:** what moves and how the camera moves, over the clip's length. One or two sentences.

Keep real places generic ("an old washi workshop", not a named temple). No people's faces when they aren't needed; hands and backs work well. Then save them all at once:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" prompt --file prompts.json
```

`prompts.json` is `{"1-4-1": {"image": "...", "motion": "..."}, ...}`. One clip: `prompt 1-4-1 --image "..." --motion "..."`.

## 3. Approval

Show the look, the avoid list and a sample of prompts. Suggest testing the look on 2–3 key frames first (`film-keyframes`, a few cents) before making the rest. When the user is happy:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" approve style
```

Changing the style later clears this approval. Then go to `film-keyframes`.
