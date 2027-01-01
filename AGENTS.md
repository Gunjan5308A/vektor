# vektor: Agent Quickstart

Compact, verified facts for working in this repo. Anything not listed here can be discovered from the repo's own scripts.

---

## What this repo is

`vektor` is a local AI video-generation pipeline: LLM-planned storyboard → Manim animation render → merged MP4. Ollama (`gemma4:e2b` from `config.py`) is the LLM backend for every step — planner, router, storyboard writer, and code writer.

- **Main entrypoint:** `python generate.py [prompt] [--verbose]`
  - Runs the full pipeline: plan → route → storyboard → (custom) code → render → TTS → `final_vid.mp4`.
  - Writes `storyboard.json` and `manimate/generated.py`; copies `scene/final_vid.mp4` → root `final_vid.mp4`.
  - Default prompt: `"neural network explaining how neural networks work"`.
- **Render only:** `python -m render.example_render <storyboard.json>` (see `RENDERING_GUIDE.md`).

---

## Agent structure & context control (local-model aware)

`generate.py` runs one LLM backend (Ollama, `gemma4:e2b`). Because it's a local model with a small context window, each sub-agent receives **only** the context it needs for its one task — never the full plan + design docs + component catalog all at once.

**Planner agent** — orchestrator only. Receives the user prompt, decides the route, and delegates to sub-agents. It does not write code or storyboards itself.

```
User prompt → Planner → delegates → sub-agents → final_vid.mp4
```

| Sub-agent | Receives | Does NOT receive | Purpose |
|---|---|---|---|
| Planner | User prompt only | Design docs, component catalog, plan | Decide route, delegate tasks |
| Router | Component catalog (names + params only) | Plan, design docs | Decide: existing template vs custom code |
| Storyboard writer | Plan + component catalog | Design docs | Break plan into scene JSON |
| Code writer | Plan + component docs | Full plan, design docs | Write new component code |
| Reviewer | Artifact (code/storyboard) + plan + design principles | — | Review against design principles, PASS/FAIL + feedback |

**Context rule:** No sub-agent gets more than its row. The planner passes only the minimal slice needed.

**Implementation:** `generate.py` implements this as a `PlannerAgent` class with sub-agent tools:
- `plan_tool(user_prompt)` — plan generation
- `route_tool(user_prompt)` — route decision (code vs storyboard)
- `storyboard_tool(plan_text, component_hint)` — storyboard JSON
- `code_tool(plan_text)` — custom component code
- `review_tool(artifact_type, artifact, plan_text)` — design review (PASS/FAIL + feedback)

The `main()` function delegates to `PlannerAgent.run()`. Each tool function is independently callable and receives only its declared context.

---

## Design review loop

After generating a storyboard or custom component code, the planner calls `review_tool` to check it against the design principles below. If review fails, the artifact is regenerated with the review feedback as context (up to 3 rounds).

**Design principles** (from `DESIGN_PRINCIPLES` in `generate.py`):

1. **Teaches, doesn't just label:** Each scene's narration must explain a concept, not just name it.
2. **Uses actual plan content:** Every param and narration uses real names, numbers, formulas from the plan — no generic placeholders.
3. **Logical flow:** Scenes follow overview → key concepts → process/flow → summary/takeaway.
4. **Visual clarity:** Theme colors only (no hex). Clean layout, proper spacing.
5. **Educational pacing:** Total video 15-45 seconds. Each scene has sufficient duration.
6. **Component appropriateness:** Right component for each concept.
7. **Accessibility:** Readable text, sufficient contrast, animations not too rapid.
8. **Single responsibility:** Each scene teaches ONE concept clearly.

---

## Setup (exact, non-obvious)

| Step | Command | Notes |
|---|---|---|
| Install core package | `pip install -e manimater-components/` | Installs the `manimate` package (source lives in `manimater-components/manimate/`), plus Manim. Run from repo root. |
| Install dev/test deps | `pip install -e "manimater-components/[dev]"` | Adds pytest. |
| Ollama | `ollama serve` (in another terminal) | Must be reachable at `http://localhost:11434`. Model: `gemma4:e2b` (`config.py` `LLM_MODEL`). `generate.py` auto-starts Ollama if unreachable. |
| TTS (Linux) | backend `kokoro` (recommended) | Set `TTS_BACKEND="kokoro"` in `config.py`. Install: `pip install kokoro-onnx soundfile`. Download model+voice from kokoro-onnx repo. Set `KOKORO_MODEL_PATH` and `KOKORO_VOICE_PATH` in `config.py`. |
| TTS (Linux, fallback) | backend `pyttsx3` + `espeak-ng` | Set `TTS_BACKEND="pyttsx3"` in `config.py`. Lower quality but works without extra models. |
| TTS (macOS) | backend `ollama` | macOS/Apple Silicon only (MLX phonon). |
| TTS (Linux + GPU) | backend `bolo` | Requires NVIDIA CUDA. `python3 -m bolo pull parler-tts-tiny-v1`. |

---

## Configuration

- **`config.py`** is the single source of truth: paths (`ROOT_DIR`, `.chroma`, `storyboard.json`, `scene/`, `final_vid.mp4`), Ollama host/model, video duration limits, TTS settings (`TTS_BACKEND`, `TTS_MODEL`).
- Edit `config.py` to change behavior across the pipeline. Do not duplicate these values elsewhere.

---

## Package boundaries (important)

- The real `manimate` package source is **`manimater-components/manimate/`** (pip-installed). It provides `registry`, `components`, `ctx`, `theme`, `preview`, `catalog`.
- Root **`manimate/`** only holds `generated.py` — a pipeline output artifact. **Do not** put components there; `from manimate.registry import get` resolves to the installed package, not root `manimate/`.
- `manimater-components/` is a separate concern with its own `AGENTS.md`, `CONTRIBUTING.md`, and component dev flow. Root `AGENTS.md` covers the pipeline/render; see `manimater-components/AGENTS.md` for authoring Manim components.

---

## Tests

- `python -m pytest` — run from repo root. **Collects tests from both `tests/` and `manimater-components/tests/`** and has no `-m 'not slow'` filter, so it will run slow Manim render tests too (~8 min).
- Fast root-only unit tests: `python -m pytest tests/` (`tests/test_pipeline.py` — duration estimation, storyboard JSON parsing, param validation, CLI parsing). These do **not** require Ollama (mocked). Run from repo root so `config.py`/`prompts.py` resolve.
- Focused: `python -m pytest tests/test_pipeline.py -k <test-name>`.
- Manimater-components package has its own pytest config (`-m 'not slow'` default, `testpaths=tests`) — run `python -m pytest` from within `manimater-components/` for its suite.

---

## Runtime / operational quirks

- `generate.py` auto-starts `ollama serve` if unreachable; wait for "✅ Ollama is up." before expecting output.
- `generate.py` overwrites `final_vid.mp4` and `storyboard.json` every run; `manimate/generated.py` is regenerated on the code path.
- Rendering needs `ffmpeg` + Manim (Cairo/Pango). Quality is set by `RENDER_QUALITY` in `config.py` (`low`/`medium`/`high`).
- TTS: `pyttsx3` works on Linux without a GPU; `bolo`/`ollama` TTS is macOS/MLX only.
- Audio is muxed into `final_vid.mp4`: `render/example_render.py` concatenates per-scene MP3s from `audio/` and muxes them with the merged video (ffmpeg `-shortest`). If no TTS audio is available, the video is silent.
- Committed generated artifacts (`storyboard.json`, `final_vid.mp4`, `scene/*.mp4`, `audio/*.mp3`, `manimate/generated.py`) are regenerated by the pipeline — do not hand-edit them.

---

## Existing instruction sources

- `RENDERING_GUIDE.md` — single-scene and storyboard rendering, ffmpeg merge, troubleshooting.
- `manimater-components/AGENTS.md` — Manim component authoring flow (separate sub-package).
- `prompts.py` — the LLM prompt templates used by the pipeline (`workflow_router`, `storyboard_prompt`, `code_writer`, `review`, `explanation_review`).
