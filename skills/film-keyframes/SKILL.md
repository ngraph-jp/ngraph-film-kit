---
name: film-keyframes
description: Make one still image (key frame) per AI shot with Google's image model, starting with a small test batch to check the film's look, then the rest in batches. Use after the style and prompts are written, to test the look on a few shots, or to redo a shot the director rejected.
---

# Step 3: Key frames

Cheap step: about $0.05 per image (2K, 16:9). Output: `clips/<clip id>/keyframe-NNN.png`, used in the animatic and later as each video clip's first frame. Every image is built from the film's look + the clip's image prompt + the avoid list, so all shots share one look.

Needs the `GEMINI_API_KEY` environment variable (see the Google Cloud setup guide).

Reference images: if the film has a reference folder (`set references_dir <folder>`, one subfolder per clip named after its id), each clip's main reference (file name starting with ★, else the first by name) goes to the model as the base image. Write that clip's image prompt as what to keep and what to change, and make it a new picture, not the reference recoloured: move the camera or change the framing, and give any people different faces, hair and clothes. A reference that is someone else's photo or a frame from their video may guide the shot; it may not become the shot. `lookalike` (below) finds key frames too close to their reference. Clips without a reference image are made from the prompt alone. Anyone on the film can add images there; nothing else needs updating.

## Real things: collect what they look like before drawing

When a shot shows a real, specific thing (a satellite, a local product, a building, a vehicle in its real colours, a craft tool), don't let the model imagine it. First find what it really looks like: photos from its maker or an official page, its size, shape, colours, what is on it, and what is *not* on it (no fold-out panels, no long antenna). Write those facts into the image prompt, plainly and completely. On the first real film, a satellite drawn from the model's imagination looked nothing like the real one, and a train came out in another line's colours, both caught only by people who knew them.

## Three ways to ask for a picture

Say which one you mean in the prompt:

- **Keep (from a reference):** a new picture of the same kind of scene: move the camera, change the framing, give people different faces, hair and clothes, change the light. The default for anything from someone else's photo or video.
- **Change only (from a reference):** the same picture with named things replaced and nothing else touched, for example "keep everything as it is; change only the performer on stage: different face, hair and clothes". For your own or licensed images, or to fix one thing in a key frame you already like. List what changes; say that everything else stays.
- **New (no reference):** from words alone, with the real-thing facts above when it is something real.

## 1. Test the look first

Before making every key frame, make 2–3 that are hard and different from each other (for example water, fire, a crowd of objects). Show the estimate and ask before running:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" keyframe 1-4-1 3-2-1 5-2-1 --estimate
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" keyframe 1-4-1 3-2-1 5-2-1
```

Open the images with the user. Ask what feels off: light, colour, realism, composition, anything that shouldn't be there (text, logos, faces). Then fix the cause:

- Wrong for every shot: change the look or the avoid list (`film-style`), then remake the test shots.
- Wrong for one shot: change that clip's image prompt (`prompt <clip> --image "..."`), then remake that shot.

Repeat until the user likes the test shots. Remaking a shot keeps the earlier image on disk and uses the new one.

## 2. Make the rest, in batches

When the look is agreed, approve the style if not done yet (`approve style`), then make the rest part by part, so the user can review as you go:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" keyframe --part 1 --estimate
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" keyframe --part 1
```

`--missing` makes every AI shot that has no key frame yet. If a shot fails (for example a safety filter), the others are still saved; reword that shot's prompt and retry it alone.

Each run rebuilds the animatic, so the key frames appear in their slots. Run `cost` for the running total.

## Rules

- Never ask the model for text, numbers, maps or logos: those are HTML.
- In-scene graph (when the user chose it, see `film-animatic`): ask for objects whose count, height or share shows the value. Spell out the exact counts and proportions, and keep the camera straight-on or overhead. Then check the still: count the objects or measure the share, and remake or edit the image until it's right. The video can't fix proportions later.
- Keep real places generic. Photos, screenshots and video frames may be given to the model as references; the key frame is the model's own image, not a copy.
- After each batch made from references, run `lookalike`. It compares each key frame with its clip's main reference (1.0 is the same picture): **COPY** (0.98 and up) means the model gave the reference back, so remake it with a prompt that moves the camera and changes the subjects; **same composition** (0.85 and up) is a reference with people or things changed but the same framing, fine for review, and worth a new framing before the film goes public.

Then go to `film-animatic`.
