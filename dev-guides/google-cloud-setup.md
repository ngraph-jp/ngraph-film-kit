# Google Cloud setup for ngraph-film-kit

This sets up the one Google Cloud project and the one API key that the plugin uses for narration (Cloud Text-to-Speech), key frames (Google's image model) and video clips (Gemini Omni 1.2 Flash). It takes about 20 minutes.

## Prerequisites

- A Google account that can create projects (for NGraph, your ngraph.jp account)
- A billing account you can link to a project (Omni video needs a paid project)
- `gcloud` installed (`brew install --cask google-cloud-sdk`), for the command-line route

## Steps

1. **Create a project.** Go to [console.cloud.google.com/projectcreate](https://console.cloud.google.com/projectcreate) and name it, for example `ngraph-film-kit`. Note the project ID.
2. **Link billing.** Go to Billing, then Link a billing account, and choose the project.
3. **Set a budget alert.** Go to Billing, then Budgets & alerts, and create a budget (for example $200) with email alerts at 50%, 90% and 100%. The plugin logs costs too, but this is the safety net.
4. **Enable the two APIs.** Run this in a terminal, with your project ID in place of `PROJECT_ID`:

   ```sh
   gcloud auth login
   gcloud config set project PROJECT_ID
   gcloud services enable generativelanguage.googleapis.com texttospeech.googleapis.com
   ```

5. **Create one API key, limited to those two APIs.**

   ```sh
   gcloud services api-keys create --display-name="film-kit" \
     --api-target=service=generativelanguage.googleapis.com \
     --api-target=service=texttospeech.googleapis.com
   ```

   Copy the `keyString` from the output. Alternatively, create the key in [Google AI Studio](https://aistudio.google.com/apikey) by importing the same project, then add the Text-to-Speech API to the key's restrictions in the Cloud console (APIs & Services, then Credentials).
6. **Store the key on your computer only.** Add it to your shell profile, so the agent's terminal can read it:

   ```sh
   echo 'export GEMINI_API_KEY="paste-key-here"' >> ~/.zshrc
   source ~/.zshrc
   ```

   Never put the key in the repo or in the shared film folder.
7. **Check that it works.** Both commands should print JSON, not an error:

   ```sh
   curl -s -H "x-goog-api-key: $GEMINI_API_KEY" \
     "https://generativelanguage.googleapis.com/v1beta/models" | grep -E 'omni|banana' | head
   curl -s -H "x-goog-api-key: $GEMINI_API_KEY" \
     "https://texttospeech.googleapis.com/v1/voices?languageCode=ja-JP" | head -20
   ```

   The first should list `gemini-omni-1.2-flash` and `gemini-nano-banana-2.1`. Then restart the agent app so it picks up the new variable.

## If something fails

- `PERMISSION_DENIED` or `API has not been used in project`: the API isn't enabled on the key's project (step 4), or the key's restrictions leave it out (step 5).
- The Omni model is missing from the list: billing isn't linked (step 2), or the project is on the free tier.

---

## Agent notes

- filmkit reads the key from the `GEMINI_API_KEY` environment variable only. It never writes it to `film.json` or the workspace, because the workspace may be on a shared drive.
- If Cloud Text-to-Speech refuses the API key, fall back to Application Default Credentials: `gcloud auth application-default login` plus `gcloud auth application-default set-quota-project PROJECT_ID`. The TTS wrapper should try the key first and ADC second.
- Model IDs verified 2026-11-25: `gemini-omni-1.2-flash` (Interactions API, 3–15 s, 360p/720p/1080p/4k), `gemini-nano-banana-2.1` (image). Re-check before a release.
