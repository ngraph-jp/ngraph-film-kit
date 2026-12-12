---
name: film-narration
description: Choose a narration voice, voice every line with Google Cloud Text-to-Speech or ElevenLabs, add it to the animatic, and lock each cut's length after the user listens through. Use after the animatic is approved, or when narration lines change.
---

# Step 5: Narration

Cheap step: the whole film's narration costs a few cents. Output: `audio/<cut id>.wav`, one per cut, added to the animatic. Each cut grows if its line needs more time than planned (audio length + a short pause). If the film has a spending cap (`set budget_usd`), `narrate` and voice samples stop at it like every paid step.

A film with no narration (music and on-screen text only) skips this step: run `set narrated off`. The animatic then drops the voice, the subtitles and the music ducking, and the narration lines stay in the storyboard only as a guide to the flow.

## 1. Choose a voice

Make the same short passage in a few voices and let the user listen. Pick a passage from the film with a quiet line and a number in it:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" narrate --samples ja-JP-Chirp3-HD-Aoede ja-JP-Chirp3-HD-Charon ja-JP-Neural2-B ja-JP-Neural2-C --text "<two or three lines from the script>"
```

Samples go to `audio/samples/`. Chirp 3 HD voices sound most natural; Neural2 voices allow finer control later (SSML).

**ElevenLabs (optional):** its voices sound closer to a real narrator. It needs its own API key (`ELEVENLABS_API_KEY`, see `dev-guides/elevenlabs-setup.md`). List the voices, then put a few in the same comparison as the Google ones:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" voices elevenlabs
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" narrate --samples elevenlabs:eleven_v4:<voice id> ja-JP-Chirp3-HD-Aoede --text "<lines>"
```

Tell the user about the plan before they choose: the free plan is for internal drafts only (no commercial use, and the credits must name elevenlabs.io). A film shown publicly needs a paid plan (Starter or above).

Then save the choice:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" set voice <voice name>
```

## 2. Voice the film

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" narrate
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" check
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" animatic
```

Only new or changed lines are voiced, and a change of voice re-voices every line; stage notes in brackets, such as （唄だけ）, are not read. Fix every `check` issue (for example, a line too fast for its cut).

The music dips under each line. If the dip feels too deep or uneven, change it with `set duck_level <0–1>`: 0.3 is the default, and higher keeps the music louder under the voice.

## 3. Listen through and lock

Render or preview the animatic with sound (see `film-animatic`) and listen to the whole film with the user and the director. Fix wording or a misread word in the storyboard, re-import, and run `narrate` again: only the changed lines are redone. Numbers on screen are not read aloud.

When the director approves:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" approve narration
```

This locks each cut's length, which the video clips are made to. Then go to `film-clips`.
