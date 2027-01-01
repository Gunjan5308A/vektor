# vektor

`vektor` is a local AI video-generation pipeline: **prompt → LLM-planned storyboard → Manim animation render → merged MP4**.
Ollama (`gemma4:e2b`) is the LLM backend for every step — planner, router, storyboard writer, and code writer.

```bash
# 1. Install (from repo root)
pip install -e manimater-components/          # Manim + the manimate component library
pip install -e "manimater-components/[dev]"   # adds pytest

# 2. Start Ollama (another terminal)
ollama serve

# 3. Generate a video from a prompt
python generate.py "explain how a neural network works" --verbose

# Output: storyboard.json, manimate/generated.py, scene/final_vid.mp4, final_vid.mp4

# 4. Render an existing storyboard JSON only
python -m render.example_render storyboard.json
```

## What it does

`python generate.py [prompt]` runs the full pipeline through a **PlannerAgent** that delegates to context-scoped sub-agent tools:

1. **Plan** — `plan_tool` turns your prompt into an animation plan (receives user prompt only)
2. **Route** — `route_tool` decides whether to use an existing component or write custom code (receives prompt + component catalog, not the plan)
3. **Storyboard** — `storyboard_tool` breaks the plan into scenes JSON (receives plan + component catalog)
4. **Code** — `code_tool` writes any needed custom Manim component (`manimate/generated.py`) (receives plan + component docs)
5. **Render** — renders each scene to `scene/` and merges into `final_vid.mp4` with TTS audio muxed in
6. **TTS** — synthesizes narration audio for each scene (`audio/`)

Each sub-agent receives only the minimal context it needs — important for the local model's small context window.

## Key commands

| Command | What it does |
|---|---|
| `python generate.py [prompt] [--verbose]` | Run the full pipeline |
| `python -m render.example_render <storyboard.json>` | Render a storyboard JSON to `scene/final_vid.mp4` |
| `python -m pytest tests/` | Fast root-only unit tests (no Ollama needed) |
| `manimate-preview <name>` | Render one component to MP4 preview |
| `manimate-catalog` | Print the component catalog |

## Structure

| Path | What |
|---|---|
| `generate.py` | Main pipeline entrypoint |
| `config.py` | Single source of truth: paths, Ollama model, video duration, TTS |
| `prompts.py` | LLM prompt templates (router, storyboard, code writer, reviewer) |
| `pipeline/` | Planner, router, code writer, storyboard, TTS helpers |
| `render/` | Scene rendering + ffmpeg merge |
| `scene/` | Rendered MP4s + merged `final_vid.mp4` |
| `manimate/` | `generated.py` output artifact (not a package source) |
| `manimater-components/manimate/` | Real `manimate` package source (registry, components, ctx, theme) |
| `tests/test_pipeline.py` | Root unit tests |
| `audio/` | Generated TTS MP3s |

## Sub-packages

- `manimater-components/` — reusable, tested Manim component library. See its [README](manimater-components/README.md) and [AGENTS.md](manimater-components/AGENTS.md) for authoring components.
- `rag/` — local RAG app (ChromaDB + Ollama). See its [README](rag/README.md). **Note:** `AGENTS.md` no longer documents RAG; it was removed from the pipeline instructions.

## Setup notes

- Ollama must be reachable at `http://localhost:11434`; `generate.py` auto-starts `ollama serve` if needed.
- Manim needs `ffmpeg`, `Cairo`, and `Pango`.
- TTS on Linux uses `pyttsx3` + `espeak-ng` (set in `config.py`). Ollama/bolo TTS is macOS-only.
- Audio is muxed into `final_vid.mp4`: per-scene MP3s from `audio/` are concatenated and muxed with the merged video (ffmpeg `-shortest`). If no TTS audio is available, the video is silent.
- Generated artifacts (`storyboard.json`, `final_vid.mp4`, `scene/*.mp4`, `audio/*.mp3`, `manimate/generated.py`) are regenerated every run — do not hand-edit them.

## Agent guidance

See [`AGENTS.md`](AGENTS.md) for compact, agent-focused instructions including per-task context control (what each step receives and what it must not).
