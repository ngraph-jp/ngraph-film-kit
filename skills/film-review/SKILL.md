---
name: film-review
description: Run a review round with the film's director, who may use their own agent. Hand them a guide and a change list, then apply their changes - storyboard edits by re-importing, everything else with plugin commands - without anyone editing the same file at once. Use when sending a cut to the director, when the director has made changes, or when the user asks how the director should request changes.
---

# Review rounds with the director

The director owns the content; the producer (the user running this plugin) owns everything the plugin makes. Each edits different files, so nothing conflicts on a shared drive:

- **Director edits:** the storyboard JSON (narration, on-screen text, figures, visuals, clip lengths, AI or figure) and a change list (look, prompts, key frames to remake, music, approvals).
- **Plugin owns:** `film.json`, `index.html`, `costs.jsonl`, `clips/`, `audio/`, `music/`, `renders/`. Never let anyone hand-edit these: `film.json` is rewritten from the storyboard on re-import, and paid steps run only where the API key is.

## 1. Send a cut

1. Render the latest animatic (see `film-animatic`) into `renders/` with the next version number, e.g. `animatic-v5-720p.mp4`.
2. Write or refresh the director's guide and change list, in the director's language:

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" review-kit --lang ja
   ```

   It writes the guide (always refreshed) and the change list (created once, never overwritten). Japanese: `監督向け_修正の手順.md`, `修正依頼.md`. English: `DIRECTOR_GUIDE.md`, `CHANGE_REQUESTS.md`.
3. To show the storyboard with each clip's images, write the storyboard page (free, read-only, rerun any time): `storyboard-page --lang ja` writes `絵コンテ_画像付き.html` (English: `storyboard.html`).
4. Tell the user which video to send and that the director's agent should read the guide first.

## 2. Apply the director's changes

1. **Storyboard edits:** re-import (the storyboard path is remembered):

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" import
   ```

   The report lists added, removed and changed clips and cuts, with what to redo for each. Changed narration is voiced again by `narrate`. A changed visual needs its image prompt checked and its key frame remade. A changed length needs its video clip remade. Any change clears the animatic approval; narration or length changes also clear the narration approval.
2. **Change list:** read each request with status open and apply it:
   - look: `style --look ... --avoid ...` (clears the style approval; remake test key frames)
   - prompt: `prompt <clip> --image ... --motion ...`
   - remake key frame: fix the prompt if needed, then `keyframe <clip>` (show the cost first)
   - music: `music add <file> --use ... --source ...`; ask the user if the track may go in the final film
   - approval: `approve <gate>`, recording the director's words in the request

   Then set each request's status to done, or on hold with the reason. Never delete requests.
3. Run `check`, rebuild the animatic, render the next version, and send it (step 1).

## Rules

- Steps that spend money still need the user's go-ahead, with the estimate, even when the director asked for them.
- If a request is unclear or breaks a film rule (text or numbers in AI footage, a real place shown recognisably, a number without a comparison), put it on hold and say why.
