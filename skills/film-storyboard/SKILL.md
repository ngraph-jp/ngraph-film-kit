---
name: film-storyboard
description: Turn a film's storyboard into film.json, one entry per cut, with each clip marked as AI footage or an HTML figure, and check its pacing. Use for the first step of a film, or after the storyboard changes.
---

# Step 1: Storyboard data

Free step. Output: `film.json` in the film folder.

## From storyboard JSON

If the user has storyboard JSON (a `cuts` list, each cut with `id`, `scene`, `sec`, `narration`, `clips`, and each clip with `id`, `sec`, `kind`), import it:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" import "<storyboard.json>"
```

- `kind` is `ai` (or `AIで作る`) for AI footage, `figure` (or `編集で作る図`) for an HTML figure.
- A cut's `chart` is either `{"type": "overlay", "text", "note"}` (one number over footage, with its comparison in `note`) or `{"type": "graph", "unit", "items": [[label, value, shown]], "note"}`.
- Importing again after the storyboard changes keeps prompts, key frames, takes and narration, and lists the clips added and removed.

## From a written storyboard

If the storyboard is a document or a conversation, write the storyboard JSON with the user cut by cut, then import it. Each cut follows one narration sentence. An AI clip is 3–15 whole seconds; split a longer cut into several clips.

## Check

Run `check` and fix every issue with the user before moving on:

- An HTML figure stays on screen at least 5 seconds.
- Narration runs at most 5 Japanese characters per second.
- A number on screen comes with a national value or rank beside it, and a cut shows at most one number.
- Clip lengths add up to the cut length.

Then go to `film-animatic`.
