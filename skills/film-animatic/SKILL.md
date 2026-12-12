---
name: film-animatic
description: Build and review the film's HTML animatic in Hyperframes (text, charts, numbers and a placeholder card for each AI shot at the storyboard's timing), then get the director's approval. Use after the storyboard is imported, or to rebuild the preview after any change.
---

# Step 4: HTML animatic

Free step. Output: `index.html` in the film folder, a Hyperframes composition of the whole film. Each AI shot shows its key frame (from `film-keyframes`), or a placeholder card if it has none yet.

If you load the Hyperframes skills for reference, never send their optional usage report (`npx hyperframes events`).

1. Build it:

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" animatic
   ```

   The draft shows narration subtitles and, in the top right, a review label (part, cut id, length, mode) so review comments can name a cut. `--final` leaves both out. If the label gets in the way or is mistaken for part of the film, turn it off for that film with `set review_labels off` (back on with `set review_labels on`), then rebuild the animatic; the subtitles stay. Each AI shot also gets a mark in the top left saying whether it will be an AI video or stay a still (`shown`, see `film-clips`); `set clip_marks off` hides the marks.

   **Transitions:** cuts are hard cuts. To begin a cut another way, give it `"transition"` in the storyboard: `"dip"` (a dip to black, 0.6 s), `"flash"` (white, 0.5 s), `"glitch"` (colour bands and a shake, 0.6 s) or `"dissolve"` (the last shot and the next overlap, the next fading in over it, 0.8 s), or `{"type": "dissolve", "sec": 1.2}`. It sits across the boundary, half before the cut and half after, so no cut or clip changes length (in a dissolve the shots play half the dissolve longer each, under each other, so both takes need those seconds: `check` flags a take that runs out or starts too early for it, `dissolve_take`). Use them where the film changes subject, not between every shot. Cut and clip lengths may be given to 0.1 s (`14.2`), for example to keep cuts on the music's beat.

   A dissolve says "the same thought continues"; a hard cut says "now this". Whatever the transition, keep moving the way the last shot was heading: if it pushed in, the next one keeps pushing in, or starts close; if it rose, the next keeps rising. Pulling back after pushing in reads as a mistake. On the first real film this was a director's rule for every scene change.

   **Built figures:** a map, chart or number scene the plugin can't draw well on its own goes in `figures/<clip id>.html`, a self-contained Hyperframes composition (1920×1080, its own `data-composition-id` of `fig-<clip id>` and GSAP timeline; 3D drawn from timeline time in an `hf-seek` listener). The animatic mounts it automatically: in place of a figure clip's card, or over an AI or footage clip with a transparent background (3D over footage). That cut's own number overlay, chart and title text are then left to the figure. The plugin never writes these files: you write them with the user, or the director's side does.

   **Maps of Japan (GSI tiles):** for a map figure, make the base picture from the Geospatial Information Authority of Japan's tiles instead of drawing one. They are free with their source shown, and real terrain reads as real at once. Needs numpy, so put `FILMKIT_EXTRA=maps` in front:

   ```sh
   FILMKIT_EXTRA=maps "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" map relief japan --box 128.5,30.5,146.2,45.8 --zoom 8
   FILMKIT_EXTRA=maps "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" map dive station --at 139.7671,35.6812 --sec 6
   ```

   - `relief` writes `maps/<name>/relief.jpg` (shaded terrain, sea in dark blue), `height.png` (grey heights, for raising the land in 3D in the figure) and `meta.json` (the tiles it covers and how to turn a longitude and latitude into a pixel, for placing labels). Zoom 8 suits all of Japan, 9–10 a prefecture; the box is west,south,east,north.
   - `dive` writes `maps/<name>/dive.mp4`: aerial photos falling from high above Japan to one point (zoom 7.5 to 16.2 by default). Above zoom 7.5 the photos have grey gaps at sea; to start from space, open on a `relief` map and cross-fade into the dive. Add the dive as a take (`take add ... --use cleared`) or as footage.
   - Each folder has `credit.txt`; `footage list` prints it with the other credits. Show it in the film's credits.
   - Place names and numbers on the map are HTML in the figure, as always.

   **In-scene graphs (the mixed approach):** for each chart or map, the user chooses between all HTML and an in-scene graph. In an in-scene graph the shape is part of the AI shot, and the figure file adds only the numbers and labels. Examples: silk skeins laid out as a pie for a 51% share; 47 lanterns along a veranda with only the 4th lit for a 4th-place rank; a stack of 4 dishes next to a stack of 11 for 4.2% against 11.5%.
   1. Key frame: the image model sets the proportions. Give exact counts and shares, and keep the camera straight-on or overhead. Check the still and remake or edit it until the proportions are right (`film-keyframes`).
   2. Video: lock the camera and ask for small motion only (`film-clips`). A still also works.
   3. Positions: take a frame from the chosen take with a 100 px grid drawn over it, and read off where each label belongs, for example with `ffmpeg -ss 1 -i take.mp4 -frames:v 1 -vf "drawgrid=w=100:h=100:t=1:c=white@0.5" grid.png`.
   4. Figure file: `figures/<clip id>.html` with a transparent background. Put the numbers and labels at those positions and time them to the action (a line traces the pie edge, then the number appears). Keep the comparison beside the number, as with any number in the film.
2. Check it in a browser engine, then preview it:

   ```sh
   cd "<film folder>" && npx --yes hyperframes@0.9.91 check
   npx --yes hyperframes@0.9.91 preview
   ```

   Fix every error. `dead_stretch` warnings on placeholder cards are expected until footage arrives.

   **Name tags over dark or busy footage:** a tag drawn with a shadow alone turns grey and hard to read over dark shots. `set tag_plate on` puts every name tag on a translucent indigo plate with white text (rebuild the animatic).

   **Show samples before a long render:** when the director is choosing between looks (a plate's opacity, a text size, where a line sits), render stills at the moments in question rather than the whole film, and show them side by side: `npx --yes hyperframes@0.9.91 snapshot --at 12,48.5 --no-end` for frames at those seconds, `npx --yes hyperframes@0.9.91 compare <a> <b> --at <seconds> --labels A,B` for variants on one sheet. Let them pick from the sheet, then build.
3. If the director can't open the preview on this computer, render a draft video they can watch anywhere. Render to a local folder first, then copy the file to the film folder:

   ```sh
   npx --yes hyperframes@0.9.91 render --quality draft --output "/tmp/animatic.mp4"
   ```

   Check every render before sending it, the final one above all. A render that lost frames part-way (the browser closed, the disk filled) can still come out at the right length, so length alone proves nothing:

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" verify-render "/tmp/animatic.mp4"
   ```

   It counts the frames against the film's length and checks the sound is there. Add `--lead-in <seconds>` if black was added in front. Don't send a render it fails.

   Then lay the render out as pages of stills, one every 2.5 s with its time on each, and go down the change list against them: every change should be there at its time, and nothing else should have moved. It is quicker than watching the whole film each round, and the director can mark a page by its times.

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" contact-sheet "/tmp/animatic.mp4" --every 2.5
   ```

   The pages go to `renders/sheets/` (24 stills a page).

4. **Approval:** the director signs off on structure, on-screen text, timing, the look of each key frame, and which AI shots become videos and which stay stills (propose a split with `shown`, as `film-clips` describes, and show it on the storyboard page). Redo any key frame they reject (`film-keyframes`) before approving. Changes go into the storyboard; re-import, rebuild and review again. When they approve:

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" approve animatic
   ```

Then go to `film-narration`.
