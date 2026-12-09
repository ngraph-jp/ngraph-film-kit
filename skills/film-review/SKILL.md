---
name: film-review
description: Run review rounds with the film's director. Take their notes as times and plain words, keep every request in the change ledger until it is seen fixed on screen, show options before building anything that needs a choice, and check each new version on its contact sheet before sending it. Use when sending a cut to the director, when the director sends notes or changes, or when the user asks how the director should request changes.
---

# Review rounds with the director

The director owns the content; the producer (the user running this plugin) owns everything the plugin makes. The director usually doesn't edit files at all: they watch, and send **a time and what they think**, in their own words. Your job is to turn each note into a change in the film without losing any, and to prove each one on screen before the next version goes out.

One round goes: send → take notes → decide → (options) → make → check → send.

## 1. Send a version

1. Run `check` (pacing, numbers with their sources) and `tags` (each name tag against the shots under it: after swapping shots, a tag can end up over the wrong place). Fix or explain each one.
2. Render the animatic (see `film-animatic`) into `renders/` with the next version number, e.g. `animatic-v5-720p.mp4`, and run `verify-render` on it.
3. Lay it out as stills, one every 2.5 s with its time:

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" contact-sheet renders/animatic-v5-720p.mp4
   ```

4. The first time, write the director's guide (and the change-request file for directors who prefer to write): `review-kit --lang ja` (`監督向け_修正の手順.md`, `修正依頼.md`; English `DIRECTOR_GUIDE.md`, `CHANGE_REQUESTS.md`). The guide tells the director the easiest way is times and words. `storyboard-page --lang ja` writes the storyboard with each clip's images.
5. Send the video and its sheet pages. Say what changed since the last version, by ledger number.

## 2. Take the notes

Put every note in the ledger as it was said, with the time and the version watched. One note, one line; split a message that asks for three things into three.

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" change add "3:40 溶接してるとこ AXと同じ映像 どっちか差し替えて" --at 3:40 --watched v5
```

- Keep the words exactly, slang and typos included. Don't tidy them into your own wording; the decision is where your wording goes.
- Do it before you change anything, so the time still points at the right cut. The command reads back that cut's narration: check it is the scene the director meant (a time near a cut boundary can land on the neighbour).
- A note about the whole film ("too dark overall") has no `--at`.
- A note that sets a standard ("a scene change keeps moving the way the last shot was heading") is also a rule: `change rule "<their words>" "<the rule in one line>" --from <n>`. Rules apply to every cut. Go through the whole film for each one, not just the place it was said.
- A note on one place often has the same cause elsewhere (one label's title too small → every label's title is too small). Fix the cause everywhere and say so in the decision.

## 3. Decide, and say it back

For each note, write what you will do in one plain sentence, and what it needs:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" change decide 4 "3:13 の溶接を別の映像に替える" --needs money
```

- `--needs options`: there is a real choice (how to show the five strategies, the wording of a line, how dark a label is). Don't pick for the director.
- `--needs money`: it needs a paid step (a new key frame or clip). Show the cost and get the user's go-ahead first, as always.
- `--needs facts`: it puts a number or claim on screen. Find the source first; if it can't be found, hold it and say so.
- Send the decisions back to the director as a short list (number, their words, the decision) before making them. A wrong decision found here costs a message; found in the next version, it costs a round.
- If a note breaks a film rule (text or numbers in AI footage, a real place shown recognisably, a number with no comparison), hold it with the reason: `change hold 7 "<why>"`.

## 4. Show options before building

For a decision that needs options, make 2–3 cheap samples of just the part in question, side by side: a few frames of the figure with `hyperframes snapshot` and `compare` (see `film-animatic`), the label in two darknesses over the real shot, or two wordings on the card. Never render the whole film or pay for clips to make a choice.

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" change options 9 samples/9-a.png samples/9-b.png samples/9-c.png
```

Send them; record the director's answer in their words with `change choose 9 "<their words>"`. The ledger won't let a change go into a version until it is chosen.

## 5. Make

Apply each decision with the plugin's commands:

- storyboard edits (narration, text, lengths, AI or figure): edit the storyboard, then `import` (the report lists what to redo)
- look: `style --look ... --avoid ...` (clears the style approval; remake test key frames)
- a shot: `prompt <clip> --image ... --motion ...`, then `keyframe <clip>` or a new clip take (show the cost first)
- a figure: edit `figures/<clip id>.html`
- music: `music add ...`; approval: `approve <gate>`, with the director's words in the ledger

If the director also wrote requests in `修正依頼.md`, put each into the ledger (`change add` with their text), then mark it there as moved to the ledger.

When a version is rendered, mark what went into it: `change made 4 5 9 --in v6`.

## 6. Check on screen, then send

"Made" is not "fixed". A change can go in and still be missing, too small, or in the wrong place on screen.

1. Render the version, run `verify-render`, and make its contact sheet.
2. `change check --in v6` lists each change made in v6 with where its cut plays now and which sheet page it is on.
3. Look at each on the sheet (and the video where motion matters). Mark it `change seen 4 --in v6`, or `change reopen 4 "<what the screen shows>"` if it isn't right. A reopened change goes back to be made.
4. Also look for things that changed but weren't asked for.
5. Send only when `change check` has nothing left for this version. In the message, list what was fixed (by number) and what is still open.

`status` shows the ledger's counts. The readable ledger is `修正台帳.md` (English `CHANGE_LOG.md`), rewritten by every `change` command; don't edit it by hand.

## Files

- **Director may edit:** the storyboard JSON and `修正依頼.md` / `CHANGE_REQUESTS.md` (append only).
- **Plugin owns:** `film.json`, `changes.json`, the ledger, `facts.json` and the fact table, `index.html`, `costs.jsonl`, `clips/`, `audio/`, `music/`, `renders/`. Never let anyone hand-edit these: `film.json` is rewritten from the storyboard on re-import, and paid steps run only where the API key is.

## Rules

- Steps that spend money still need the user's go-ahead, with the estimate, even when the director asked for them.
- Never drop a note. Every one ends seen or held, with the reason.
- When a problem keeps coming back and a machine could catch it (the same picture used twice, a render cut short), say so to the user: it belongs in `check`, not in more care.
