# ngraph-film-kit

Make a short narrated film with AI, one approved step at a time.

ngraph-film-kit is an agent plugin. It walks someone with no video-production background from a storyboard to a finished film: still key frames, an HTML animatic, narration, AI video clips and the final edit. It stops for your approval at every step and shows the cost before anything that spends money. It never generates the whole film at once.

It was built while making a 5-minute documentary-style film about a region's industries, and every feature here was used on that film.

## How it works

1. **Storyboard:** your storyboard becomes structured data, one entry per cut. Each clip is AI footage, a built figure (chart, map, title) or licensed real footage. Pacing is checked, for example that narration isn't too fast for its cut.
2. **Style and prompts** (free): you agree one shared look for the film. Then each AI shot gets an image prompt and a motion prompt.
3. **Key frames** (about $0.05 each): one still per AI shot, from Google's image model. A real photo can be the base of a shot.
4. **HTML animatic** (free): the whole film is laid out in [Hyperframes](https://github.com/heygen-com/hyperframes) at its real timing, with on-screen text, charts and maps. You decide which shots become video and which stay as stills.
5. **Narration** (a few cents): Google Cloud Text-to-Speech, or ElevenLabs for a more human voice. Cut lengths are then locked to the voice.
6. **Video clips** (the main cost, about $0.07 a second at 720p): Gemini Omni animates each approved key frame. It starts with a few test clips, then works in batches.
7. **Finish:** the takes drop into the same timeline. Music sits underneath and dips under the voice. Then the film is rendered.

Along the way, a director can review each cut, with their own agent if they like. They get a guide, a change list and a storyboard page with every shot's images. They edit only those, never the plugin's files. The director and the person running the plugin can be the same person.

### Charts and numbers

Numbers and words are always drawn in HTML, never by the AI, because video models garble text. For each chart or map you choose one of two approaches:

- **All HTML:** a 2D or 3D chart drawn over the footage or on its own.
- **In-scene graph:** the chart is made of things in the shot, and the numbers are HTML on top. For example, a row of 47 paper lanterns with only the 4th one lit shows a 4th-place rank.

## Requirements

- An agent app that can run plugins with local scripts. Tested in Claude Code; Claude Desktop is next.
- [uv](https://docs.astral.sh/uv/) and Python 3.12+, Node 22+, and FFmpeg. On macOS: `brew install uv node ffmpeg`
- A Google Cloud project with billing, for Gemini Omni, the image model and Cloud Text-to-Speech. See [dev-guides/google-cloud-setup.md](dev-guides/google-cloud-setup.md).
- Optional: an ElevenLabs account for narration. See [dev-guides/elevenlabs-setup.md](dev-guides/elevenlabs-setup.md).

## Install

In Claude Code (2.1.275 or later):

```
/plugin install ngraph-film-kit --marketplace ngraph-jp/ngraph-film-kit
```

On earlier versions, add the marketplace first:

```
/plugin marketplace add ngraph-jp/ngraph-film-kit
/plugin install ngraph-film-kit@ngraph-film-kit
```

API keys are read from environment variables (`GEMINI_API_KEY`, and `ELEVENLABS_API_KEY` if you use it), never from the film folder.

## Make a film

Ask your agent to make a film, for example: "I want to make a 3-minute film about our workshop." The `film` skill starts, asks for a folder for the film and takes you through the steps. When you come back later, it checks where the film is up to and resumes there.

The film folder holds everything:

- `film.json`: the whole project
- `clips/`: key frames and every video take
- `audio/`: narration
- `music/`: the tracks used
- `figures/`: built charts and maps
- `renders/`: the rendered videos
- `costs.jsonl`: every paid call and its cost

It's also the Hyperframes project, so you can preview the film in a browser at any time.

## Costs

The plugin logs every paid API call and keeps a running total (`cost`). As a guide, one 5-minute film with about 45 AI shots cost about $22 to its review cut:

- key frames: $7.56, with two rounds of most shots
- video for half the shots: $14.35
- narration: $0.13

Allow for remakes on top. Prices are list prices checked in November 2026; check Google's and ElevenLabs' pricing pages for current rates.

## Rules the plugin keeps

- Numbers and text are HTML, never AI video.
- Real places stay generic in AI shots. Real photos may be used as the base of a shot, but only licensed footage is shown as-is, with its credits.
- Every take of a clip is kept with how it was made, and one is marked as used.
- Music and video takes not cleared for use are refused in the final build. A take made elsewhere is added with where it came from, how it was made and what it cost.
- References guide new pictures; `lookalike` finds key frames that copy their reference, and the same picture used twice in the film.
- Music: the kit leads the user through making a track for the film with Suno (instrumental, several tries chosen against the animatic, a paid plan for commercial use) and marks only cleared tracks for the final film.
- Numbers on screen come from a fact table (`fact`) with each one's source, year and exact wording; `check` lists any without. Name tags are checked against the shots under them (`tags`).
- AI takes can play from their good part (`choose --start`), be softened to sit with filmed footage (`take grade`), and dissolve into the next shot. Paid steps stop at a spending cap (`set budget_usd`).
- Finishing (`film-finish`): the film ends with its music (`fit-music`, `music-tail`), one grade goes over every shot, end credits are built from the film's own lines and every licence's, and `handoff` writes how it was made, every shot and every source. Text can be a heading or a centred message, name tags can come in and go mid-cut, and number cards start from templates (`figure-new`).
- The director's notes (a time and their own words) go into a change ledger (`change`). Each gets a decision said back, options to choose from when there's a choice, and stays open until it is seen fixed on the next version's contact sheet: going into a version doesn't count as fixed.
- A render is checked frame by frame (`verify-render`) before it is sent, not by its length, and laid out as pages of stills (`contact-sheet`) to check each change on.
- Maps of Japan come from GSI tiles (`map relief`, `map dive`), with the credit they need.

## Development

```sh
make check   # format, lint (ruff), type check (pyright), tests (pytest)
```

- The command line is `python -m filmkit`. The skills run it through `scripts/filmkit.sh`, which keeps its own environment outside the plugin folder.
- Skills live in `skills/` (one per step, plus `film` as the entry point).
- The Python package is in `filmkit/`.

## License

[MIT](LICENSE)
