"""Render scenes from an example JSON file.

This script reads a JSON example file (like those in manimater-components/examples/)
and renders each scene listed in it, then merges them into a final video.
All rendered files are stored under the ``scene/`` directory.

Usage:
    python -m render.example_render manimater-components/examples/synchronous_motor.json
    
    # or with just the filename if run from the manimater-components dir:
    python -m render.example_render examples/synchronous_motor.json
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import importlib
from pathlib import Path
import shutil

from config import SCENE_DIR, ROOT_DIR, RENDER_QUALITY, RENDER_TIMEOUT
from manimate.components import load_all
from manimate.registry import get

QUALITY_FLAGS = {"low": "-ql", "medium": "-qm", "high": "-qh"}


def get_scene_dir() -> Path:
    """Return the ``scene/`` directory path, creating it if needed."""
    scene_dir = SCENE_DIR
    scene_dir.mkdir(parents=True, exist_ok=True)
    return scene_dir


def render_scene(component_name: str, params: dict | None = None, seconds: float = 5.0, quality: str = RENDER_QUALITY) -> Path | None:
    """Render a single scene and return the MP4 path, or None on failure."""
    # Import generated custom components so they're registered in the registry.
    # load_all() only scans standard component packs; manimate/generated.py
    # (written by the pipeline's code writer) must be loaded explicitly.
    try:
        gen_path = ROOT_DIR / "manimate" / "generated.py"
        if gen_path.exists():
            spec = importlib.util.spec_from_file_location("manimate_generated", str(gen_path))
            if spec and spec.loader:
                gen_module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(gen_module)
    except Exception:
        pass  # generated.py may not exist yet; standard components still load

    load_all()
    comp = get(component_name)
    if comp is None:
        print(f"⚠️  Component {component_name!r} not found, skipping.")
        return None

    quality_flag = QUALITY_FLAGS.get(quality, "-ql")
    scene_dir = get_scene_dir()
    media_dir = Path(tempfile.mkdtemp(prefix="manim_example_"))

    env = {
        **{"PYTHONPATH": str(ROOT_DIR)},
        "PATH": "/usr/bin:/bin",
        "MANIMATER_COMPONENT": component_name,
        "MANIMATER_SECONDS": str(seconds),
        "MANIMATER_PARAMS": json.dumps(params) if params else "",
    }

    preview_script = str(ROOT_DIR / "manimater-components" / "manimate" / "preview.py")

    cmd = [
        sys.executable, "-m", "manim",
        quality_flag,
        "--media_dir", str(media_dir),
        "-o", component_name,
        preview_script,
        "PreviewScene",
    ]

    try:
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=RENDER_TIMEOUT)
        videos = sorted(media_dir.rglob(f"{component_name}.mp4"))
        if proc.returncode != 0 or not videos:
            print(f"❌ Failed to render {component_name}")
            if proc.stderr:
                print(f"   stderr: {proc.stderr[-300:]}")
            return None

        # Save to scene/ directory
        target = scene_dir / f"{component_name}.mp4"
        import shutil
        shutil.copyfile(videos[0], target)
        shutil.rmtree(media_dir, ignore_errors=True)
        return target
    except Exception as e:
        print(f"❌ Exception rendering {component_name}: {e}")
        return None


def merge_videos_ffmpeg(input_files: list[Path], output_path: Path = SCENE_DIR / "final_vid.mp4") -> Path:
    """Merge MP4 files into a single output using ffmpeg concat filter.

    Videos are expected to be under ``scene/``. The merged output is saved
    to ``scene/final_vid.mp4`` by default.
    """
    if not input_files:
        raise ValueError("No video files to merge.")

    # Build file list using absolute paths (ffmpeg -safe 0 accepts absolute paths)
    list_file = Path("file_list.txt")
    with list_file.open("w") as f:
        for inp in input_files:
            # Use absolute path for the concat list
            abs_path = str(inp.resolve().absolute().as_posix())
            f.write(f"file '{abs_path}'\n")

    out_str = str(output_path.resolve().absolute().as_posix())
    cmd = [
        "ffmpeg",
        "-y",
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


def concatenate_audio(audio_files: list[Path], output_path: Path) -> Path:
    """Concatenate audio files into a single MP3 file using ffmpeg concat.

    Re-encodes to MP3 (-c:a libmp3lame) so it works regardless of whether the
    inputs are MP3 or WAV/PCM (e.g. from the pyttsx3 TTS backend). Using
    -c copy fails because the concat demuxer requires all inputs to share the
    same codec, and WAV/PCM inputs cannot be copied as MP3.
    """
    if not audio_files:
        raise ValueError("No audio files to concatenate.")

    list_file = Path("audio_file_list.txt")
    with list_file.open("w") as f:
        for inp in audio_files:
            abs_path = str(inp.resolve().absolute().as_posix())
            f.write(f"file '{abs_path}'\n")

    out_str = str(output_path.resolve().absolute().as_posix())
    cmd = [
        "ffmpeg",
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-c:a", "libmp3lame",
        "-q:a", "4",
        out_str,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    list_file.unlink(missing_ok=True)

    if result.returncode != 0:
        print(f"❌ ffmpeg audio merge failed:\n{result.stderr}")
        raise RuntimeError(f"ffmpeg audio merge failed: {result.stderr}")

    print(f"✅ Merged {len(audio_files)} audio files into {output_path}")
    return output_path


def mux_audio_with_video(video_path: Path, audio_path: Path, output_path: Path) -> Path:
    """Mux an audio track into a video file using ffmpeg.

    Uses ``-shortest`` so the output length matches the shorter of video/audio.
    """
    cmd = [
        "ffmpeg",
        "-y",
        "-i", str(video_path.resolve().absolute().as_posix()),
        "-i", str(audio_path.resolve().absolute().as_posix()),
        "-c", "copy",
        "-map", "0:v:0",
        "-map", "1:a:0",
        "-shortest",
        str(output_path.resolve().absolute().as_posix()),
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode != 0:
        print(f"❌ ffmpeg mux failed:\n{result.stderr}")
        raise RuntimeError(f"ffmpeg mux failed: {result.stderr}")

    print(f"✅ Muxed audio into {output_path}")
    return output_path


def main(argv: list[str] | None = None) -> int:
    """Main entry point."""

    if argv is None:
        argv = sys.argv[1:]

    if not argv:
        print("Usage: python -m render.example_render <path_to_example.json>")
        print("Example: python -m render.example_render manimater-components/examples/synchronous_motor.json")
        return 1

    json_path = Path(argv[0]).resolve()
    if not json_path.exists():
        print(f"❌ File not found: {json_path}")
        return 1

    # Load the example JSON
    with open(json_path) as f:
        data = json.load(f)

    print(f"📖 Loaded example: {data.get('title', json_path.name)}")
    scenes = data.get("scenes", [])
    print(f"Found {len(scenes)} scenes to render")

    load_all()

    rendered_files: list[Path] = []
    for i, scene_def in enumerate(scenes, 1):
        comp_name = scene_def.get("component")
        params = scene_def.get("params", {})
        seconds = float(scene_def.get("duration", 5.0))
        print(f"[{i}/{len(scenes)}] Rendering {comp_name}...")

        result = render_scene(comp_name, params, seconds=seconds)
        if result is not None:
            rendered_files.append(result)
            print(f"   ✅ Saved as {result.name}")
        else:
            print(f"   ❌ Failed to render {comp_name}")

    if not rendered_files:
        print("❌ No videos were rendered.")
        return 1

    # Merge all rendered videos into scene/final_vid.mp4
    output = Path("scene/final_vid.mp4")
    merge_videos_ffmpeg(rendered_files, output)

    # Mux per-scene TTS audio into the final video if available
    audio_files = []
    for scene_def in scenes:
        audio_path = scene_def.get("audio_path")
        if audio_path and Path(audio_path).exists():
            audio_files.append(Path(audio_path))

    if audio_files:
        temp_audio = Path("scene/_final_audio.mp3")
        concatenate_audio(audio_files, temp_audio)
        muxed = Path("scene/final_vid_with_audio.mp4")
        mux_audio_with_video(output, temp_audio, muxed)
        shutil.move(str(muxed), str(output))
        temp_audio.unlink(missing_ok=True)

    print(f"\n🎉 Done! Final video at: {output.resolve()}")

    # Also create a copy in the root for convenience (optional)
    root_final = Path("final_vid.mp4")
    if not root_final.exists():
        if output.exists():
            shutil.copyfile(output, root_final)
            print(f"📌 Also copied to root: {root_final}")

    return 0


if __name__ == "__main__":
    sys.exit(main())