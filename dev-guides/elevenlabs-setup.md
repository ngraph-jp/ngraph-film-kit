# ElevenLabs setup for ngraph-film-kit

ElevenLabs is an optional narration engine. Its voices sound closer to a real narrator than Google Cloud Text-to-Speech, which stays the default. Setup takes about 10 minutes. You only need it if you want an ElevenLabs voice.

## Prerequisites

- An ElevenLabs account ([elevenlabs.io](https://elevenlabs.io)).
- A plan that fits how the film will be used. Check [elevenlabs.io/pricing](https://elevenlabs.io/pricing) for current terms.
  - **Free:** fine for internal drafts. It gives about 10,000 characters a month, which is a few full voicings of a 5-minute film.
    - No commercial use, and the film's credits must name elevenlabs.io.
    - Voice Library voices can't be used through the API, only ElevenLabs' default voices.
  - **Starter or above:** needed before a film is shown publicly or delivered to a client. It includes a commercial licence.

## Steps

1. **Create an API key.** In ElevenLabs, open Developers, then API Keys, and create a key.
   - Name it, for example, `film-kit`.
   - If you restrict the key, allow at least Text to Speech, plus Voices (read) so the plugin can list voices.
   - Copy the key.
2. **Store the key on your computer only.** Add it to your shell profile so the agent's terminal can read it. Never put the key in the repo or in a shared film folder.

   ```sh
   echo 'export ELEVENLABS_API_KEY="paste-key-here"' >> ~/.zshrc
   source ~/.zshrc
   ```

   Then restart the agent app so it picks up the new variable.
3. **Check that it works.** List the voices:

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" voices elevenlabs
   ```

   Each line ends with a ready-to-use voice name, such as `elevenlabs:eleven_v4:Xb7hH8MSUJpSbSDYk0k2`. Most of these voices are English-accented, but the `eleven_v4` model speaks Japanese with any of them. Listen before choosing.
4. **Compare voices and choose one.** Ask your agent to read the same lines in a few voices. It can mix Google and ElevenLabs voices in one comparison, and the samples go to `audio/samples/`.

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" narrate --samples elevenlabs:eleven_v4:<voice id> ja-JP-Chirp3-HD-Aoede --text "<two or three lines from the script>"
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" set voice elevenlabs:eleven_v4:<voice id>
   ```

   Changing the voice re-voices every cut the next time `narrate` runs.

## If something fails

- `No ElevenLabs API key`: the variable isn't set in the agent's terminal. Check step 2, and restart the agent app.
- `401`: the key is wrong or was deleted. Create a new one.
- `402` or a quota error: the month's credits are used up. Wait for the reset, or move to a paid plan.
- A voice can't be used: Voice Library voices need a paid plan for API use. Pick one listed by `voices elevenlabs`.

---

## Agent notes

- filmkit reads the key from `ELEVENLABS_API_KEY` only and never writes it to `film.json` or the workspace. If the key is only in `~/.zshrc` and the agent's shell started before it was added, load it per command without printing it: `eval "$(grep '^export ELEVENLABS_API_KEY=' ~/.zshrc)"`.
- Voice names are `elevenlabs:<model id>:<voice id>`, and any other name goes to Google Cloud TTS (`filmkit/elevenlabs_api.py`, `cli.speech_engine`).
- The request is `POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=pcm_24000`, saved as 24 kHz mono WAV. 44.1 kHz PCM needs the Pro plan. `language_code: "ja"` is sent for every model except `eleven_multilingual_v2`, which refuses it.
- `voices elevenlabs` calls `GET /v2/voices?voice_type=default`. `non-community` returns nothing on a fresh account.
- Costs are logged at the API list price ($0.08 per 1,000 characters) even on the free plan, so the ledger errs high.
- The terms above were checked 2026-11-27. Re-check before a release.
