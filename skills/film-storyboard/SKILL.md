---
name: film-storyboard
description: Turn a film's storyboard into film.json, one entry per cut, with each clip marked as AI footage or an HTML figure, and check its pacing. Use for the first step of a film, or after the storyboard changes.
---

# Step 1: Storyboard data

Free step. Output: `film.json` in the film folder.

## From storyboard JSON

If the user has storyboard JSON (a `cuts` list, each cut with `id`, `scene`, `sec`, `narration`, `clips`, and each clip with `id`, `sec`, `kind`), import it:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" import "<storyboard.json>"
```

- `kind` is `ai` (or `AIで作る`) for AI footage, `figure` (or `編集で作る図`) for an HTML figure.
- A cut's `chart` is either `{"type": "overlay", "text", "note"}` (one number over footage, with its comparison in `note`) or `{"type": "graph", "unit", "items": [[label, value, shown]], "note"}`.
- Importing again after the storyboard changes keeps prompts, key frames, takes and narration, and lists the clips added and removed.

## From a written storyboard

If the storyboard is a document or a conversation, write the storyboard JSON with the user cut by cut, then import it. Each cut follows one narration sentence. An AI clip is 2–15 whole seconds; split a longer cut into several clips.

## Check

Run `check` and fix every issue with the user before moving on:

- An HTML figure stays on screen at least 5 seconds.
- Narration runs at most 5 Japanese characters per second.
- A number on screen comes with a national value or rank beside it, and a cut shows at most one number.
- Every number on screen is in the fact table, with its source and year, in the exact words it may be shown in. `check` lists numbers without one (`number_without_source`).
- Clip lengths add up to the cut length.

## Text on screen

Besides `on_screen_text`, a cut may say how it is shown:

- `"text_style": "heading"`: large, with a short gold rule under it, for the opening of a part.
- `"text_style": "message"`: the film's message, in the centre, fading in slowly and out before the cut ends. Write it without 、 or 。 (`check` flags them); break lines with ／ only if the director wants. Use it a few times in a film at most.
- `"tag_at": 3, "tag_until": 8`: the name tag comes in 3 s into the cut and goes at 8 s, for a cut whose subject appears partway. Either may be left out (from the start, to the end). `tag_until` must come after `tag_at`, and `check` flags a tag shorter than 1 s or outside its cut (`tag_times`).

Numbers shown as a card (several "No. 1" facts one after another, or ours beside the national value) are built figures: `figure-new <clip> --kind rank-roll` or `--kind pair` writes a starting card in `figures/`. Replace every word in double square brackets with rows from the fact table, exactly as recorded; `check` lists any left (`figure_placeholder`), and reads the figure's HTML text for numbers like any other text on screen, so keep the words on screen in the HTML, not in its script. After that the file is the user's and the plugin never changes it.

## The fact table

Before a number goes into the storyboard, find where it comes from (the statistics office, ministry or company that published it, and the table or report) and record it:

```sh
"${CLAUDE_PLUGIN_ROOT}/scripts/filmkit.sh" --workspace "<film folder>" fact add "共働き世帯の割合 全国1位（2020年）" --source "総務省 統計でみる都道府県のすがた（国勢調査）" --year 2020 --url "<page>" --note "全国平均と並べて出す" --cut 3-1
```

- The first argument is exactly what will be on screen. Keep it as the source says it: don't round, don't turn "生産額の割合" into "シェア", don't drop the year. A rewrite that sounds safer can claim something else.
- `--note` holds the comparison, the definition, and how *not* to say it (a ranking that changes with the definition, an estimate that must say "推計").
- `--cut` limits it to the cuts it is used in; leave it out for a number used anywhere.
- A number you can't find a source for doesn't go on screen. Say so to the user; offer a word instead ("全国トップクラス") only if the user agrees.

It writes `データ表.md` (English `FACTS.md`) for the director. `fact list` shows the table and any number on screen without a source.

Then go to `film-style`.
