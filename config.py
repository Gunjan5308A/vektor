"""
config.py - Central configuration for the vektor project.

All configuration lives here. Edit this file to change behavior
across the entire pipeline.
"""

from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------------------
# Project paths
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent
CHROMA_DIR = ROOT_DIR / ".chroma"
STORYBOARD_PATH = ROOT_DIR / "storyboard.json"
SCENE_DIR = ROOT_DIR / "scene"
SCENE_DIR.mkdir(parents=True, exist_ok=True)
FINAL_VIDEO_PATH = ROOT_DIR / "final_vid.mp4"
GENERATED_CODE_PATH = ROOT_DIR / "manimate" / "generated.py"
AUDIO_DIR = ROOT_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)
FILE_LIST_PATH = ROOT_DIR / "file_list.txt"

# ---------------------------------------------------------------------------
# Ollama / LLM configuration
# ---------------------------------------------------------------------------
OLLAMA_HOST = "http://localhost:11434"
OLLAMA_BASE_URL = "http://localhost:11434/v1"
OLLAMA_API_KEY = "ollama"

# LLM Models
LLM_MODEL = "gemma4:e2b"

# ---------------------------------------------------------------------------
# Video settings
# ---------------------------------------------------------------------------
VIDEO_MIN_DURATION = 15.0
VIDEO_MAX_DURATION = 300.0
WORDS_PER_MINUTE = 150
RENDER_QUALITY = "low"  # low, medium, high
RENDER_TIMEOUT = 120  # seconds

# ---------------------------------------------------------------------------
# TTS settings
# ---------------------------------------------------------------------------
# Ollama's native TTS (phonon) is macOS/Apple Silicon only (MLX).
# For Linux + NVIDIA GPU, use bolo-speech models via plugin:torch engine.
# Pull a model with: python3 -m bolo pull parler-tts-tiny-v1
# Available bolo models: parler-tts-tiny-v1, f5-tts-v1-base, spark-tts-0.5b, kokoro-v1.0-mlx
#
# For better quality Linux TTS without GPU, use kokoro (onnx) backend.
# Install: pip install kokoro-onnx soundfile
# Download a voice: https://github.com/nazarialice/kokoro-onnx (e.g., voices/bf_alice.onnx)
# Set KOKORO_MODEL_PATH and KOKORO_VOICE_PATH in config.py or environment.
#
# For immediate Linux TTS without GPU, use pyttsx3 backend (uses espeak-ng):
TTS_ENABLED = True
TTS_MODEL = "kokoro"                   # kokoro | parler-tts-tiny-v1 | f5-tts-v1-base | spark-tts-0.5b
TTS_VOICE = None                       # model-dependent (e.g., "default", "alloy", "jon")
TTS_OUTPUT_DIR = AUDIO_DIR
TTS_BACKEND = "kokoro"                 # "ollama" | "bolo" | "pyttsx3" | "kokoro"

# Kokoro-specific settings (only used when TTS_BACKEND == "kokoro")
KOKORO_MODEL_PATH = None               # Path to kokoro-v1.0.onnx (download from kokoro-onnx repo)
KOKORO_VOICE_PATH = None               # Path to voice .bin/.pt file
KOKORO_SPEED = 1.0                     # Speech speed multiplier (0.5 - 2.0)
KOKORO_LANG = "en-us"                  # Language code (en-us, en-gb, es, fr, ja, zh, etc.)

# ---------------------------------------------------------------------------
# Pipeline settings
# ---------------------------------------------------------------------------
DEFAULT_PROMPT = "neural network explaining how neural networks work"
MAX_REFINE_ROUNDS = 3
MAX_RENDER_RETRIES = 2
MAX_STORYBOARD_RETRIES = 2