# Rendering Scenes and Storyboards with manimater-components

This guide documents how to render scenes and merge them into videos using the
manimater-components framework.

## Overview

The framework provides:

1. **Individual scene rendering** - Render single manim scenes to MP4
2. **Storyboard rendering** - Render multiple scenes from a JSON definition
3. **Parallel rendering** - Render scenes concurrently for speed
4. **FFmpeg merging** - Concatenate multiple MP4 files into one video

All rendered files are stored under the `scene/` directory.

---

## Directory Structure

```
/vektor/
├── render/           # Rendering scripts
│   ├── render_all.py      # Render all 93 registered components
│   └── example_render.py  # Render from JSON storyboard
├── scene/            # Rendered MP4 files
│   ├── title_card.mp4
│   ├── ac_waveform.mp4
│   ├── final_vid.mp4     # Merged compilation
│   └── ... (all individual scenes)
├── manimater-components/  # Component definitions
│   ├── examples/          # JSON storyboards
│   └── components/        # Python scene functions
└── final_vid.mp4         # Root-level merged video (optional)
```

---

## 1. Render a Single Scene

Use the preview script built into manimater-components:

```bash
# From the vektor root directory
env PATH=$PATH python -c "
import sys
sys.path.insert(0, '.')
from manimate.components import load_all
from manimate.registry import get
from pathlib import Path
import tempfile
import subprocess
import json

load_all()

# Render title_card with specific params
comp = get('title_card')
params = {'title': 'My Title', 'subtitle': 'My Subtitle'}

media_dir = Path(tempfile.mkdtemp(prefix='manim_'))
env = {
    'PYTHONPATH': str(Path('.').resolve()),
    'PATH': '/usr/bin:/bin',
    'MANIMATER_COMPONENT': 'title_card',
    'MANIMATER_SECONDS': '5',
    'MANIMATER_PARAMS': json.dumps(params),
}

preview_path = str(Path('.').resolve() / 'manimater-components' / 'manimate' / 'preview.py')
cmd = [
    sys.executable, '-m', 'manim',
    '-ql',           # low quality (fastest); use '-qm' or '-qh' for higher quality
    '--media_dir', str(media_dir),
    '-o', 'title_card',
    preview_path,
    'PreviewScene',
]

proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
videos = sorted(media_dir.rglob('title_card.mp4'))
if videos:
    import shutil
    target = Path('title_card.mp4')
    target.write_bytes(videos[0].read_bytes())
    shutil.rmtree(media_dir, ignore_errors=True)
    print(f'✅ Rendered to {target}')
else:
    print('❌ Failed to render')
    print(proc.stderr[-300:] if proc.stderr else '')
"
```

**Quality flags:**
- `-ql` = low quality (fastest, recommended for rendering many scenes)
- `-qm` = medium quality
- `-qh` = high quality

**Params** are component-specific. Check each component's `example` dict for available params.

---

## 2. Render from a JSON Storyboard

The `example_render.py` script renders all scenes defined in a JSON file and merges them.

### Example JSON (e.g., `manimater-components/examples/synchronous_motor.json`):

```json
{
  "title": "How a synchronous motor works",
  "scenes": [
    {
      "component": "title_card",
      "params": {
        "title": "How a Synchronous Motor Works",
        "subtitle": "Rotating fields and locked rotors"
      },
      "narration": "A synchronous motor turns at exactly the speed of the supply..."
    },
    {
      "component": "ac_waveform",
      "params": {
        "phases": 3,
        "frequency_hz": 50,
        "title": "Three-phase supply"
      },
      "narration": "Three AC currents, each shifted by 120 degrees..."
    }
    # ... more scenes
  ]
}
```

### Render the storyboard:

```bash
cd /vektor
python -m render.example_render manimater-components/examples/synchronous_motor.json
```

### Output:

```
📖 Loaded example: How a synchronous motor works
Found 6 scenes to render
[1/6] Rendering title_card...   ✅ Saved as title_card.mp4
[2/6] Rendering ac_waveform...  ✅ Saved as ac_waveform.mp4
[3/6] Rendering rotating_field... ✅ Saved as rotating_field.mp4
[4/6] Rendering equation...     ✅ Saved as equation.mp4
[5/6] Rendering synchronous_motor... ✅ Saved as synchronous_motor.mp4
[6/6] Rendering callout...      ✅ Saved as callout.mp4
✅ Merged 6 videos into scene/final_vid.mp4

🎉 Done! Final video at: /vektor/scene/final_vid.mp4
```

**Files created:**
- `scene/<component_name>.mp4` - Each individual scene
- `scene/final_vid.mp4` - Merged compilation (ffmpeg concat, stream copy)
- `final_vid.mp4` (optional) - Also copied to root directory

---

## 3. Render All Registered Components

Render all 93 components in the registry (skips those with missing optional plugins):

```bash
cd /vektor
python -m render.render_all
```

**Output:** Renders scenes in parallel (4 workers, low quality `-ql`), saves to `scene/`,
and merges into `final_vid.mp4` at the root.

---

## 4. Custom: Render & Merge Manually

If you need custom rendering logic:

```python
from render.render_all import main
main()  # or: python -m render.render_all
```

Or use the lower-level functions:

```python
from render.example_render import render_scene, merge_videos_ffmpeg

# Render individual scenes
scenes = ["title_card", "ac_waveform", "synchronous_motor"]
rendered = []
for name in scenes:
    result = render_scene(name, params={"title": "My Title"})
    if result:
        rendered.append(result)

# Merge into final video
merge_videos_ffmpeg(rendered, Path("scene/final_vid.mp4"))
```

---

## 5. Component Parameters

Each component declares its parameters in its `example` dict. To find available params:

```python
from manimate.components import load_all
from manimate.registry import all_components

load_all()
for comp in all_components():
    print(f"{comp.name}: {list(comp.example.keys())}")
```

Common parameter types:
- `title` / `subtitle` - Text captions
- `phases` - Number of AC phases (for waveforms)
- `frequency_hz` - Frequency in Hertz
- `poles` - Number of poles (for motors)
- `latex` - LaTeX formula string
- `text` - Callout text
- `kind` - Callout kind ("takeaway", "warning", etc.)

---

## 6. Troubleshooting

| Issue | Solution |
|-------|----------|
| `PluginMissing: manim-dsa not available` | Skip that component; it requires an optional plugin |
| `FileNotFoundError: low not found` | Ensure quality flag is `'-ql'` not `'low'` |
| Black/empty video | Try higher quality (`-qm` or `-qh`) |
| ffmpeg merge fails | Ensure all videos have same resolution/format |
| Components render but merge produces corrupt video | Verify all MP4s were fully written before merging |

---

## Quick Start Checklist

- [ ] `cd /vektor && pip install -e ".[dev]"` (installs manim, ffmpeg deps)
- [ ] `manimate-preview --list` (list all components)
- [ ] Render single scene or JSON storyboard
- [ ] Check `scene/` directory for individual MP4s
- [ ] Verify `scene/final_vid.mp4` merged compilation
- [ ] Optional: `final_vid.mp4` also available at root