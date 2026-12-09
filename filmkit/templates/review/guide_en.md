# Director's guide: how to request changes ({{title}})

Write what you want changed in one of two places below. Don't edit any other file.

## Watch the latest version

In `renders/`, the video with the highest version number (v1, v2…).

To see the storyboard next to its images, open `storyboard.html` in the film folder in a browser (the producer rebuilds it with `filmkit storyboard-page`).

## The easiest way: watch, then send times and words

You don't have to open any file. While watching, send the producer **the time in the video and what you think, in your own words** (chat or messages are fine).

- For example: "3:40, the welding: same shot as in the AX part, swap one" or "it's too dark overall".
- No clip ids or file names needed. The producer finds the scene from the time and keeps your words as they are, one line each, in `CHANGE_LOG.md`.
- For each, the producer writes back what they will do (the decision). If it's not what you meant, say so then.
- Where there's a choice to make (how to show something, wording, how dark), you'll see 2–3 options before anything is built, and pick one.
- Each new version comes with a contact sheet: a still every 2.5 s with its time. The producer checks every change on it before sending, and you can check them there too.
- Tell them standards that apply to the whole film too ("a scene change keeps moving the way the last shot was heading"). They go into the log's rules and get applied to every scene.

"Where to write" below is for when you (or your agent) want to edit the files yourself.

## Adding reference images

`{{references}}` has one folder per clip, named starting with the clip id (for example `5-14-1_aerial`). Either side just puts images in it.
- Start the file name of the image you most want used with ★ (for example `★rice-fields.jpg`). Without one, the first image by name is used.
- The ★ image goes to the AI as the base of the key frame (its place, layout and subjects stay; the light and colour move toward the film's look).
- To build a map, chart or number scene yourself, put it in `figures/<clip id>.html` (a Hyperframes composition) and the animatic uses it. A sketch alone goes in the clip's folder as a reference image.
- Showing a real photo as-is is separate: start the clip's Japanese visual description with 【実写】.

## Where to write

1. **Edit the storyboard file directly** (`{{storyboard}}`)
   - narration
   - on-screen text and name tags
   - number overlays and charts
   - the visual description (both languages)
   - clip lengths, and whether a clip is AI footage or an HTML figure
   - a clip that should show a real place or thing with a licensed photo or video: start its Japanese visual description with 【実写】, and name the source and its terms in a change request
2. **Ask in `CHANGE_REQUESTS.md`** (the producer applies it with the plugin)
   - the look of the whole film
   - a shot's image or motion prompt
   - remaking a key frame (say what's wrong)
   - whether an AI shot becomes an AI video or stays a still (the storyboard page marks each one "AI video" or "still")
   - music (which track, from where, how loud)
   - approvals (for example "animatic approved", "narration approved")

## Rules when editing the storyboard

- An AI clip is 2–15 whole seconds. A figure stays at least 5 seconds. A cut's clips add up to the cut's length.
- Narration runs at most 5 Japanese characters per second.
- On-screen text split with 「／」 appears one line at a time, on a figure card or over footage.
- One number per cut, always with a national value or rank beside it.
- Don't change a clip's id (such as `3-2-1`). Give a new clip a new id.

When you're done, tell the producer. Re-importing lists what changed and what has to be made again.

---

## For agents

### May edit

- `{{storyboard}}` (the storyboard JSON)
- `CHANGE_REQUESTS.md` (append only; never delete earlier requests)
- New music files: put them outside the film folder and give their path in a change request

### Don't edit (the plugin makes and manages these)

- `film.json`, `changes.json`, `CHANGE_LOG.md`, `facts.json`, `FACTS.md`, `index.html`, `costs.jsonl`, `package.json`, `hyperframes.json`, `meta.json`
- `clips/`, `audio/`, `music/`, `renders/`

Why:
- `film.json` is rewritten from the storyboard on every re-import, so edits made there are lost.
- Steps that cost money (key frames, narration, video) run on the producer's computer, which holds the API key.
- Shared drives don't merge edits made at the same time, so two people never edit the same file.

### Storyboard JSON

- `cuts[]`: `id`, `scene`, `sec`, `mode`, `narration`, `on_screen_text`, `name_tag`, `chart`, `group`, `clips[]`
  - `chart`: `null`, `{"type": "overlay", "text": "...", "note": "comparison"}`, or `{"type": "graph", "unit": "...", "items": [["label", value, "shown"]], "note": "..."}`
- `clips[]`: `id`, `sec`, `kind` (`ai` or `figure`), `visual_ja`, `visual_en`
- Notes in brackets in the narration are not read aloud.

### Writing a change request

Append one request at a time in the format of `CHANGE_REQUESTS.md`, with `Status: open`. The producer changes it to `done` or `on hold (reason)`.
