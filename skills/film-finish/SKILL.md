---
name: film-finish
description: Finish an approved film for showing outside: end it with its music, one grade over every shot, the end credits, a black lead-in, the final render and its checks, and the handoff folder. Use when the director has approved the last animatic, or to redo any of these before a new release.
---

# Step 7: Finish

Nothing here costs money. Do it after the director approves the last draft, and again for each new release.

## 1. End with the music

When the film is cut to a track, the film ends with the track: don't cut the song off, and don't let it stop before the picture does.

If the last chord stops dead, first let it ring on past the end of the file (once per track):

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" music-tail 1 --sec 4
```

It adds an echo of the last second only, fading over `--sec`; the song itself is not changed and the original file stays. Then fit the film to the music, ring-out included:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" fit-music
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" fit-music --apply
```

It lengthens or shortens cuts a tenth of a second at a time until the film ends where the music ends (the last track, or a cue's `--length`; `--end <seconds>` for another point), within the storyboard rules and the takes' lengths, and leaves cuts timed by their narration alone. Show the list to the director before `--apply`. If it can't get there, it says so: add or drop a shot, or start the music later. Then run `snap` again if the film is cut on the beat (`film-music`), and `check` (a longer last cut can need a longer take).

## 2. One grade over every shot

Every shot gets the same finishing grade, so AI shots, footage and stills sit together as one film. Text and figures are not graded.

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" set finish_brightness 1.08
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" set finish_contrast 0.95
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" set finish_saturation 0.9
```

1 is unchanged. Change one at a time, in small steps (0.05), and judge on the contact sheet with the director. "Too dark to see" is the most common note: raise brightness a little and lower contrast, don't push saturation. On the first real film, a strong look made the whole film dark, and easing it was the fix. A single AI shot that looks too crisp next to filmed footage is `take grade` (`film-clips`), not this.

## 3. End credits

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" set credit_lines "制作 <maker> | 音楽 <how the music was made> | ナレーション <voice>"
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" set credits_sec 6
```

Lines are separated by `|`. The credits sit over the film's last seconds (`credits_sec`, default 5), on a dark plate so they read over any picture, and end on the picture rather than black. They sit where name tags do, so `check` flags a tag still up when they come in (`credits_over_tag`): end the tag earlier with `tag_until`, or shorten `credits_sec`. The film's own lines come first; every line a licence asks for (footage, GSI maps) is added after them by itself, so never type those. Ask the user what to name for the music and the voice: a paid ElevenLabs voice and Suno need no credit, the free ElevenLabs plan does (see `film-narration`, `film-music`).

## 4. Final render and checks

1. `check` and `tags`: fix or explain every line.
2. `lookalike`: no shot twice by accident.
3. `animatic --final` (refuses reference music and reference takes), then render at high quality to a local folder:

   ```sh
   npx --yes hyperframes@0.9.91 render --quality high --output "/tmp/film-final.mp4"
   ```

   The film is 1920×1080; 720p takes are scaled up in it, so there is no separate upscale step.
4. A short black lead-in lets a player start without clipping the first frame. Add 1.5 s if the director wants one:

   ```sh
   ffmpeg -i "/tmp/film-final.mp4" -vf "tpad=start_duration=1.5:color=black" -af "adelay=1500:all=1" -c:v libx264 -crf 16 -c:a aac "/tmp/film-final-lead.mp4"
   ```

5. `verify-render "<file>" --lead-in 1.5` (leave `--lead-in` out if none) and `contact-sheet "<file>"`. Go down the change ledger against the sheet one last time. Don't send a render that fails.

## 5. Hand it over

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" handoff --render "/tmp/film-final-lead.mp4"
```

It writes `handoff/` with how the film was made (steps, look, money spent), every shot (what is on screen, how it was made, its prompt) and every source (music, footage, maps, credits), and copies in the final render, the fact table and the change ledger. Send that folder only, never the whole film folder (it holds keys and working files).
