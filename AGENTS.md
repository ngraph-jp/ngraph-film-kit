# ngraph-film-kit

An open-source agent plugin that walks someone with no video-production background through making a short narrated film with AI: storyboard → HTML animatic → narration → key frames → AI video clips → final edit. It stops for the user's approval at every step and never generates everything at once.

- Runs in: agent apps that can run a plugin with local scripts (Claude Desktop first; ChatGPT not yet confirmed)
- Uses: Google Cloud (Gemini Omni video, Google's image model, Cloud Text-to-Speech) and Hyperframes (HTML/CSS video editing and rendering)
- Needs: Python and Node on the user's computer

## Rules

- Maps, charts, numbers and text are always built in HTML (including 3D drawn in HTML), never with AI video.
- Real places stay generic or use licensed footage. Photos, screenshots and video frames may be given to the models as references for a shot; only licensed footage is shown in the film as-is.
- Every take of a clip is kept with how it was made; one take is marked as used.
- Log the cost of every Google API call and keep a running total.
- This repo is public. Never commit client material, API keys, generated media, or local paths.
