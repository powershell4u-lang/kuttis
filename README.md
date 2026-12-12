# Magix Kids (kuttis)

Automated Malayalam educational Reels for the Facebook Page **കുഞ്ഞുങ്ങൾക്കായി** (children aged 3–8).
This is a separate project from the PowerShell Academy `magix-video-engine`. It reuses that engine's
architecture (storyboard → narration timeline → Manim → FFmpeg → queue/receipts) but has its own
configuration, queue, storyboards, receipts and credentials.

## How it works

```
Make.com ──► reads publishing_queue.json (first "pending")
         ──► Gemini + prompts/gemini_director_prompt.txt + templates + catalog ──► storyboard JSON
         ──► commits storyboards/<ID>.json and triggers "Kids - Generate Video"

GitHub Actions (render.yml)
  validate → reserve queue (processing) → illustrations → Malayalam narration (Edge TTS)
  → Manim render (audio-timed) → FFmpeg merge → verify (1080x1920, 30fps, duration)
  → upload artifact → rendered → [optional Facebook publish → published]
  on failure → recover (failed / verification_pending)
```

## Layout

| Path | Purpose |
|---|---|
| `kids/scene.py` | Manim component library (story, learning, interactive, branding) |
| `kids/art.py` | Offline storybook illustrations (characters, objects, backgrounds); images contain no text |
| `kids/images.py` | Pluggable image providers (`procedural`, `local`, `pollinations`) with cache + fallback |
| `kids/tts.py`, `kids/narration.py` | Pluggable TTS (`edge`, `elevenlabs`, `google`), per-scene audio, measured timeline, word sync |
| `kids/validate.py` | Storyboard validator (catalog, template sequence, assets, stage, safety, queue) |
| `kids/queue.py` | Queue lifecycle, duplicate prevention, recovery |
| `kids/publish.py` | Facebook Reel publisher (disabled by default) |
| `kids/pipeline.py` | `validate / assets / narrate / render / merge / verify / frames / run` |
| `catalog/animation_catalog.json` | The only components the AI may use |
| `templates/video_templates.json` | 9 templates with allowed sequences |
| `prompts/gemini_director_prompt.txt` | AI director instructions |
| `publishing_queue.json` | 100 topics, 13 categories (regenerate: `tools/generate_initial_queue.py`) |
| `storyboards/` | Proof-of-concept storyboards KID001–KID003 |

## Render a video on GitHub (preview, nothing published)

1. Repo → **Actions** → **Kids - Generate Video** → **Run workflow**.
2. `storyboard`: `storyboards/KID001_alphabet_amma.json`, untick **use_queue**, leave **publish** unticked.
3. When the run finishes, download the artifact `kids-KID001` (contains `final.mp4`, `report.json`, `contact_sheet.png`).

## Run locally (optional, slow on a laptop)

```powershell
python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt   # needs ffmpeg on PATH
.\tools\run_local.ps1 run storyboards\KID001_alphabet_amma.json
python -m pytest -q tests
```

## Configuration

`config/kids_config.json` holds brand, palette, font, TTS and image providers, and Facebook settings.

| Setting | Where | Default |
|---|---|---|
| TTS provider | `tts.provider` or repo variable `KIDS_TTS_PROVIDER` | `edge` (ml-IN-SobhanaNeural, free) |
| ElevenLabs (optional, paid) | secrets `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` | unset |
| Google TTS (optional) | secret `GOOGLE_TTS_API_KEY` | unset |
| Image provider | `images.provider` | `procedural` (free, offline) |
| Facebook publishing | repo variable `KIDS_PUBLISH_ENABLED=true` (and `facebook.enabled` in config) | **off** until the variable is set |
| Publishing route | repo variable `KIDS_PUBLISH_MODE` | `make` (Make.com posts the Reel; see `docs/MAKE_PUBLISH_SETUP.md`) |
| Make webhook | secret `MAKE_PUBLISH_WEBHOOK_URL` | unset |
| Direct API mode only | secrets `KIDS_FACEBOOK_PAGE_ID`, `KIDS_FACEBOOK_PAGE_ACCESS_TOKEN` | unset. Never reuse the PowerShell Academy secrets. |

Fonts: Noto Sans Malayalam (OFL) static instances bundled in `assets/fonts/`.
