# manimater-components: Agent Quickstart

This file captures the essential, verified facts an agent needs to work in this repo without guessing. Anything not listed here is either irrelevant or can be discovered from the repo's own scripts.

---

## Developer commands (exact, non-obvious)

| Command | What it does |
|---|---|
| `pip install -e ".[dev]"` | Install the package with dev deps (needs ffmpeg, Cairo, Pango for Manim) |
| `./scripts/install_plugins.sh` | Install community Manim packages (optional; only needed if component wraps a plugin) |
| `manimate-preview --list` | List every component in the catalog |
| `manimate-preview <name>` | Render preview MP4 for a component (uses its own `example` params) |
| `manimate-catalog` | Print the component catalog to stdout (no arg needed) |
| `manimate-catalog > catalog.json` | Export catalog to file (required before pushing a component PR) |
| `python -m pytest` | Run the test suite; default filter `-m 'not slow'` skips video-render tests |
| `python -m pytest -m 'not slow'` | Explicitly skip the slow (real video) suite |
| `python scripts/check_community.py` | Fast static checks — no Manim installed, runs in seconds. CI's first gate. |
| `python scripts/check_pr_policy.py --base origin/main --head HEAD --head-ref component/binary_heap --title "feat(community): add binary_heap" --body-file body.md` | Check PR policy compliance (branch title, naming, checklist, generated files, size limits). |
| `python -m manimate.catalog > catalog.json && python scripts/gen_docs.py` | **Regenerate catalog and docs** — CI fails if these are stale. Must be run after any component change. |
| `python -m manimate.preview <name> --params '{"steps": ["a"]}'` | Preview with awkward input to test forgiving parameters. |

---

## Monorepo / package boundaries

- This is a **single Python package** (`manimater-components` / `manimate`).
- `manimate/components/` holds the core component packs (one module per subject).
- `manimate/components/community/` is the **contribution boundary**: one `.py` file per component, auto-loaded.
- Community contributions must not affect core files; changes to `.github/`, `scripts/`, safety check, or packaging always need a maintainer review.
- The `manimate/viz/` directory contains lower-level building blocks (`core`, `ml_advanced`, `microelectronics`, `signals`, `power`, `finance`).

---

## How to run a single test or focused verification

- **One component test**: `python -m pytest tests/community/test_<name>.py` (or just `python -m pytest` from repo root).
- **Fast static check only** (no Manim): `python scripts/check_community.py`
- **PR policy check** (title, branch name, checklist, generated files size): `python scripts/check_pr_policy.py`
- **Dry run of every community component** (runs `check_community.py` + pytest on each): included in `python -m pytest` (add `-m 'not slow'` to skip video renders).

---

## Component development flow (the real entrypoint)

1. **Branch**: `git switch -c component/<name> upstream/main`
2. **Write component**: Copy `_template.py` → `manimate/components/community/<name>.py`. The file must declare exactly one `@component(...)` and the name must match the filename (snake_case).
3. **Write tests**: `tests/community/test_<name>.py` — test plain-Python logic + edge cases (empty, one item, max, long labels).
4. **Preview**: `manimate-preview <name>` — watch it render from the component's own `example` params.
5. **Run checks** (in this order, as CI does):
   - `python scripts/check_community.py` — fast static rules (safety, naming, docstring, no `import *`, no `print()`)
   - `python -m pytest` — including dry run of every community component
   - `python -m manimate.catalog > catalog.json && python scripts/gen_docs.py` — regenerate catalog + docs. **CI fails if these are stale.**
6. **Commit & push**: `git add manimate/components/community/<name>.py tests/community/test_<name>.py catalog.json docs skills` + `git commit -m "feat(community): add <name>"`
7. **Open PR** from `component/<name>` branch. Title must start `feat(community): add <name>`.

**Never commit generated files** (videos, large bins) — CI checks reject them. Only `assets/` images for README are allowed.

---

## Testing quirks

- **Slow tests**: marked with `@pytest.mark.slow`; they render real video with Manim (needs ffmpeg, Cairo, Pongo). Default `python -m pytest` skips them via `-m 'not slow'`. Only run these if you want to verify actual video output.
- **Edge-case tests**: every community test must cover `empty`, `one item`, `maximum`, and `long labels`.
- **Safety check**: component files must not use `import *`, `print()`, `eval`/`exec`, open files, or network. Allowed imports are listed in `manimate/components/community/_safety.py`.
- **Module docstring**: every component file must have a docstring (one or two sentences on what it teaches).
- **Component name = filename**: the `@component` name must match the `.py` filename (stem).

---

## Generated code / codegen / build artifacts

- **`catalog.json`**: machine-readable list of every component (name, domain, description, parameters, example). Exported via `manimate-catalog` or `python -m manimate.catalog`. Hand to an LLM as the pick menu. **Must be regenerated** after any component change (`python -m manimate.catalog > catalog.json`).
- **Generated docs**: `python scripts/gen_docs.py` regenerates reference docs. CI checks both `catalog.json` and generated docs.
- **`skills/manimater-components/references/catalog.md`**: skill-generated reference; regenerated along with docs.
- **No generated videos** committed. Previews are rendered by CI and attached as Artifacts; locals should not commit `.mp4`, `.mov`, `.webm`, `.avi`, `.gif`, `.png`, `.jpg` files.

---

## Environment / runtime quirks

- Manim requires `ffmpeg`, `Cairo`, and `Pango` — see https://docs.manim.community/en/stable/installation.html.
- The `manimate-preview` and `manimate-catalog` scripts are installed by `pip install -e ".[dev]"` and also available as `python -m manimate.preview` and `python -m manimate.catalog`.
- Component scene stage is ~12.4 x 5.8 units; bottom is for captions. Use `ctx.fit(mob)` to scale, `ctx.remaining` to track time, `Ctx.beat(remaining, n)` for reveals.
- Colours come from `manimate.theme` — never write hex colours.

---

## Constraints from existing instruction files (preserved)

- See `CONTRIBUTING.md` for the full PR policy, checklist, and five design questions (Teaches, Params, Layout, Beats, Failure cases).
- See `docs/WRITING_A_COMPONENT.md` for component anatomy, rules, and test guidance.
- See `docs/SYNC.md` before moving or renaming any file in `manimate/`, `examples/`, or `tests/` — those are synced to the Manimater app by CI.
- See `scripts/check_pr_policy.py` for the exact PR policy that CI enforces.
- See `_safety.py` for the exact allowed-import list for community components.