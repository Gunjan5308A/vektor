# manimater-components: Agent Quickstart

Compact, verified facts an agent needs to work in this repo without guessing. Anything not listed here is either irrelevant or can be discovered from the repo's own scripts.

---

## Developer commands (exact, non-obvious)

| Command | What it does |
|---|---|
| `pip install -e ".[dev]"` | Install with Manim deps (ffmpeg, Cairo, Pango) |
| `python scripts/check_community.py` | Fast static check — no Manim needed; CI's first gate |
| `python scripts/check_pr_policy.py --base origin/main --head HEAD --head-ref component/<name> --title "feat(community): add <name>"` | Validate PR policy compliance |
| `python -m pytest` | Run test suite; `-m 'not slow'` skips video-render tests |
| `python -m manimate.catalog > catalog.json && python scripts/gen_docs.py` | **Regenerate catalog + docs** — CI fails if stale; run after any component change |
| `manimate-preview <name>` | Render preview MP4 from component's own `example` params |
| `manimate-catalog` | Print component catalog to stdout |

---

## Monorepo / package boundaries

- Single Python package: `manimater-components` / `manimate`.
- `manimate/components/community/` = contribution boundary: one `.py` file per component, auto-loaded.
- `manimate/viz/` = lower-level building blocks (`core`, `ml_advanced`, `signals`, `power`, `finance`).
- Community contributions must not affect core files; packaging/safety changes need maintainer review.

---

## Component development flow

1. **Branch**: `git switch -c component/<name> upstream/main`
2. **Write component**: Copy `_template.py` → `manimate/components/community/<name>.py`. Must declare exactly one `@component(...)`; name must match filename (stem).
3. **Write tests**: `tests/community/test_<name>.py` — plain-Python logic + edge cases (empty, one item, max, long labels).
4. **Run checks** (in this order, as CI does):
   - `python scripts/check_community.py` — fast static rules (safety, naming, docstring, no `import *`, no `print()`)
   - `python -m pytest` — dry run of every community component
   - `python -m manimate.catalog > catalog.json && python scripts/gen_docs.py` — regenerate catalog + docs. **CI fails if stale.**
5. **Commit**: `git add manimate/components/community/<name>.py tests/community/test_<name>.py catalog.json docs skills`
6. **Open PR**: from `component/<name>` branch. Title must start `feat(community): add <name>`.

**Never commit generated files** (videos, large bins). Only `assets/` images for README are allowed.

---

## Testing quirks

- **Slow tests**: marked `@pytest.mark.slow`; render real video with Manim. Default `python -m pytest` skips via `-m 'not slow'`.
- **Edge-case tests**: every community test must cover `empty`, `one item`, `maximum`, and `long labels`.
- **Safety check**: no `import *`, `print()`, `eval`/`exec`, open files, or network. Allowed imports in `_safety.py`.
- **Module docstring**: one or two sentences on what the component teaches.
- **Component name = filename**: the `@component` name must match the `.py` filename (stem).

---

## Generated code / build artifacts

- **`catalog.json`**: machine-readable component list. **Must be regenerated** after any component change (`python -m manimate.catalog > catalog.json`).
- **Generated docs**: `python scripts/gen_docs.py` regenerates reference docs. CI checks both `catalog.json` and generated docs.
- **No generated videos** committed. Previews rendered by CI as Artifacts; locals should not commit `.mp4`, `.mov`, `.webm`, `.avi`, `.gif`, `.png`, `.jpg` files.

---

## Environment / runtime quirks

- Manim requires `ffmpeg`, `Cairo`, and `Pango`.
- Colours come from `manimate.theme` — never write hex colours.
- Component scene stage is ~12.4 x 5.8 units; bottom is for captions. Use `ctx.fit(mob)` to scale, `ctx.remaining` to track time, `Ctx.beat(remaining, n)` for reveals.

---

## Existing instruction file references

- See `CONTRIBUTING.md` for the full PR policy, checklist, and five design questions (Teaches, Params, Layout, Beats, Failure cases).
- See `docs/WRITING_A_COMPONENT.md` for component anatomy, rules, and test guidance.
- See `docs/SYNC.md` before moving/renaming any file in `manimate/`, `examples/`, or `tests/` — synced to Manimater app by CI.
- See `scripts/check_pr_policy.py` for the exact PR policy that CI enforces.
- See `_safety.py` for the exact allowed-import list for community components.