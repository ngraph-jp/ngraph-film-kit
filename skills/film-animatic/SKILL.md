---
name: film-animatic
description: Build and review the film's HTML animatic in Hyperframes (text, charts, numbers and a placeholder card for each AI shot at the storyboard's timing), then get the director's approval. Use after the storyboard is imported, or to rebuild the preview after any change.
---

# Step 2: HTML animatic

Free step. Output: `index.html` in the film folder, a Hyperframes composition of the whole film. Each AI shot shows its key frame (from `film-keyframes`), or a placeholder card if it has none yet.

If you load the Hyperframes skills for reference, never send their optional usage report (`npx hyperframes events`).

1. Build it:

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" animatic
   ```

   The draft shows clip labels and narration subtitles for review. `--final` leaves them out.
2. Check it in a browser engine, then preview it:

   ```sh
   cd "<film folder>" && npx --yes hyperframes@0.9.91 check
   npx --yes hyperframes@0.9.91 preview
   ```

   Fix every error. `dead_stretch` warnings on placeholder cards are expected until footage arrives.
3. If the director can't open the preview on this computer, render a draft video they can watch anywhere. Render to a local folder first, then copy the file to the film folder:

   ```sh
   npx --yes hyperframes@0.9.91 render --quality draft --output "/tmp/animatic.mp4"
   ```

4. **Approval:** the director signs off on structure, on-screen text, timing and the look of each key frame. Redo any key frame they reject (`film-keyframes`) before approving. Changes go into the storyboard; re-import, rebuild and review again. When they approve:

   ```sh
   "${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" approve animatic
   ```

Then go to `film-narration`.
