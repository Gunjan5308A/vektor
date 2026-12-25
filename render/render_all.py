"""Render all scenes in parallel and merge with ffmpeg into final_vid.mp4.

Usage:
    python -m render.render_all   # from the vektor root directory

This script:
1. Loads all registered manimater-components
2. Renders each scene in parallel using manim
3. Saves each rendered MP4 to the scene/ directory
4. Collects all rendered MP4 files
5. Merges them sequentially using ffmpeg concat filter into final_vid.mp4
"""

from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

from manimate.components import load_all
from manimate.registry import all_components

QUALITY = "low"  # Use -ql for low quality (fastest); "-qm" or "-qh" for higher quality
WORKERS = 4  # Number of parallel render workers


def get_media_dir() -> Path:
    """Return a temporary directory for manim media output."""
    import tempfile
    return Path(tempfile.mkdtemp(prefix="manim_render_"))


def render_scene(component_name: str, quality: str = QUALITY) -> Path | None:
    """Render a single component scene and return the path to the MP4, or None on failure."""
    from manimate import registry
    from manimate.components import load_all

    load_all()
    comp = registry.get(component_name)
    if comp is None:
        print(f"⚠️  Component {component_name!r} not found, skipping.")
        return None

    media_dir = get_media_dir()
    quality_flag = {"low": "-ql", "medium": "-qm", "high": "-qh"}.get(quality, "-ql")

    # Resolve the preview.py path relative to the project root
    project_root = Path(__file__).resolve().parents[1]
    preview_script = str(project_root / "manimater-components" / "manimate" / "preview.py")

    env = {
        **{"PYTHONPATH": str(project_root)},
        "PATH": "/usr/bin:/bin",
        "MANIMATER_COMPONENT": component_name,
        "MANIMATER_SECONDS": "8",
        "MANIMATER_PARAMS": "",
    }

    name = component_name
    cmd = [
        sys.executable, "-m", "manim",
        quality_flag,
        "--media_dir", str(media_dir),
        "-o", name,
        preview_script,
        "PreviewScene",
    ]

    try:
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
        videos = sorted(media_dir.rglob(f"{name}.mp4"))
        if proc.returncode != 0 or not videos:
            print(f"❌ Failed to render {component_name}: returncode={proc.returncode}")
            if proc.stderr:
                print(f"   stderr: {proc.stderr[-500:]}")
            return None
        if "Traceback" in proc.stderr:
            print(f"⚠️  {component_name} had errors during render (check above).")
            # Still use the video if it exists
        # Save to both the original location and scene/ directory
        source_video = videos[0]
        # Save to scene/ directory
        scene_dir = Path("scene")
        scene_dir.mkdir(parents=True, exist_ok=True)
        scene_target = scene_dir / f"{name}.mp4"
        scene_target.write_bytes(source_video.read_bytes())
        # Also save to current directory (original behavior)
        target = Path(f"{name}.mp4")
        target.write_bytes(source_video.read_bytes())
        # Cleanup temp dir
        import shutil
        shutil.rmtree(media_dir, ignore_errors=True)
        return target
    except Exception as e:
        print(f"❌ Exception rendering {component_name}: {e}")
        return None


def merge_videos_ffmpeg(input_files: list[Path], output_path: Path = Path("final_vid.mp4")) -> Path:
    """Merge a list of MP4 files into a single output using ffmpeg concat filter."""
    if not input_files:
        raise ValueError("No video files to merge.")

    # Create a concat text file
    list_file = Path("file_list.txt")
    with list_file.open("w") as f:
        for inp in input_files:
            # Use absolute path and escape any special characters
            abs_path = str(inp.resolve().absolute().as_posix())
            f.write(f"file '{abs_path}'\n")

    # Use ffmpeg concat filter (safe with filenames that have no spaces issues)
    out_str = str(output_path.resolve().absolute().as_posix())
    cmd = [
        "ffmpeg",
        "-y",  # overwrite
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        out_str,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    list_file.unlink(missing_ok=True)

    if result.returncode != 0:
        print(f"❌ ffmpeg merge failed:\n{result.stderr}")
        raise RuntimeError(f"ffmpeg merge failed: {result.stderr}")

    print(f"✅ Merged {len(input_files)} videos into {output_path}")
    return output_path


def main() -> None:
    """Render all scenes in parallel and merge into final_vid.mp4."""
    load_all()
    components = all_components()
    print(f"Found {len(components)} components to render.")

    # Render all scenes in parallel
    rendered_files: list[Path] = []
    with ProcessPoolExecutor(max_workers=WORKERS) as executor:
        futures = {
            executor.submit(render_scene, comp.name, QUALITY): comp.name
            for comp in components
        }
        for future in as_completed(futures):
            name = futures[future]
            try:
                result = future.result()
                if result is not None:
                    rendered_files.append(result)
                    print(f"✅ {name}: rendered {result}")
                else:
                    print(f"❌ {name}: failed to render")
            except Exception as e:
                print(f"❌ {name}: exception - {e}")

    # Sort files by component name for deterministic order
    rendered_files.sort(key=lambda p: p.name)

    if not rendered_files:
        print("❌ No videos were rendered. Exiting.")
        return

    # Merge all rendered videos into final_vid.mp4
    output = Path("final_vid.mp4")
    merge_videos_ffmpeg(rendered_files, output)
    print(f"\n🎉 All done! Final video at: {output.resolve()}")


if __name__ == "__main__":
    main()