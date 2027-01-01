"""
TTS (text-to-speech) module for the vektor pipeline.

Supports multiple backends:
1. **Ollama** (`ollama`): macOS only - phonon model
2. **bolo-speech** (`bolo`): Linux + NVIDIA CUDA via plugin:torch engine
3. **pyttsx3** (`pyttsx3`): Cross-platform, uses espeak-ng on Linux (no GPU needed)
4. **kokoro-onnx** (`kokoro`): High-quality local TTS, works on Linux without GPU.
   Requires: pip install kokoro-onnx soundfile
   Download model + voice from: https://github.com/nazarialice/kokoro-onnx

Set TTS_ENABLED=True, TTS_BACKEND, and TTS_MODEL in config.py.
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import tempfile

from config import (
    TTS_ENABLED,
    TTS_MODEL,
    TTS_VOICE,
    TTS_OUTPUT_DIR,
    OLLAMA_BASE_URL,
    OLLAMA_API_KEY,
    TTS_BACKEND,
    KOKORO_MODEL_PATH,
    KOKORO_VOICE_PATH,
    KOKORO_SPEED,
    KOKORO_LANG,
)

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - openai may not be installed
    OpenAI = None  # type: ignore


class TTSClient:
    """Text-to-speech client supporting multiple backends.

    - Ollama: macOS only - phonon model
    - bolo-speech: Linux + NVIDIA CUDA via plugin:torch engine
    - pyttsx3: Cross-platform, uses espeak-ng on Linux (no GPU needed)

    If TTS_ENABLED is False or no TTS model is configured, this client
    gracefully degrades to a no-op and returns None.
    """

    def __init__(self) -> None:
        self.enabled = TTS_ENABLED and TTS_MODEL is not None
        self.backend = TTS_BACKEND
        self._client = None
        self._kokoro = None

        if self.enabled:
            TTS_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

            if self.backend == "ollama":
                if OpenAI is None:
                    self.enabled = False
                    print("⚠️  TTS enabled (ollama backend) but openai package not installed")
                else:
                    self._client = OpenAI(
                        base_url=OLLAMA_BASE_URL,
                        api_key=OLLAMA_API_KEY,
                    )
            elif self.backend == "bolo":
                self._check_bolo_server()
            elif self.backend == "pyttsx3":
                try:
                    import pyttsx3  # type: ignore
                    self._pyttsx3 = pyttsx3
                except ImportError:
                    self.enabled = False
                    print("⚠️  TTS enabled (pyttsx3 backend) but pyttsx3 not installed")
            elif self.backend == "kokoro":
                self._init_kokoro()

    def _check_bolo_server(self) -> None:
        """Check if the bolo-speech server is running."""
        import urllib.request
        import urllib.error

        try:
            urllib.request.urlopen("http://localhost:8000/v1/models", timeout=2)
        except Exception:
            self.enabled = False
            print(
                "⚠️  TTS enabled (bolo backend) but bolo-speech server is not running.\n"
                "   Start it with: python3 -m bolo serve\n"
                "   Then load a model with: python3 -m bolo load parler-tts-tiny-v1"
            )

    def is_available(self) -> bool:
        """Return True if TTS is ready to generate audio."""
        return self.enabled

    def synthesize(self, text: str, output_path: Path | None = None, voice: str | None = None) -> Path | None:
        """Generate speech from text and save to an MP3/WAV file.

        Args:
            text: The text to speak.
            output_path: Where to save the output audio file. If None, a temp file is used.
            voice: Voice identifier (model-dependent).

        Returns:
            Path to the generated audio file, or None if TTS is disabled/unavailable.
        """
        if not self.enabled:
            return None

        if output_path is None:
            output_path = TTS_OUTPUT_DIR / f"tts_{abs(hash(text)) % 100000}.mp3"
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        try:
            if self.backend == "ollama":
                return self._synthesize_ollama(text, output_path, voice)
            elif self.backend == "bolo":
                return self._synthesize_bolo(text, output_path, voice)
            elif self.backend == "pyttsx3":
                return self._synthesize_pyttsx3(text, output_path, voice)
            elif self.backend == "kokoro":
                return self._synthesize_kokoro(text, output_path, voice)
        except Exception as exc:  # pragma: no cover - TTS errors are non-fatal
            print(f"⚠️  TTS synthesis failed: {exc}")
            return None
        return None

    def _synthesize_ollama(self, text: str, output_path: Path, voice: str | None) -> Path | None:
        """Synthesize using Ollama's OpenAI-compatible /v1/audio/speech endpoint."""
        response = self._client.audio.speech.create(
            model=TTS_MODEL,
            voice=voice or TTS_VOICE or "alloy",
            input=text,
            response_format="mp3",
        )
        response.write_to_file(str(output_path))
        return output_path

    def _synthesize_bolo(self, text: str, output_path: Path, voice: str | None) -> Path | None:
        """Synthesize using bolo-speech's OpenAI-compatible /v1/audio/speech endpoint."""
        import httpx

        with httpx.Client(timeout=60.0) as client:
            response = client.post(
                "http://localhost:8000/v1/audio/speech",
                json={
                    "model": TTS_MODEL,
                    "input": text,
                    "voice": voice or TTS_VOICE or "default",
                    "response_format": "mp3",
                },
            )
            response.raise_for_status()
            output_path.write_bytes(response.content)
            return output_path

    def _synthesize_pyttsx3(self, text: str, output_path: Path, voice: str | None) -> Path | None:
        """Synthesize using pyttsx3 (espeak-ng on Linux)."""
        import pyttsx3

        engine = pyttsx3.init()
        if voice:
            engine.setProperty("voice", voice)
        engine.save_to_file(text, str(output_path))
        engine.runAndWait()
        return output_path

    def _init_kokoro(self) -> None:
        """Initialize kokoro-onnx TTS backend, falling back to pyttsx3 if unavailable."""
        try:
            from kokoro import KModel  # type: ignore
        except ImportError:
            print(
                "⚠️  kokoro-onnx not installed; falling back to pyttsx3 TTS.\n"
                "   To use kokoro: pip install kokoro-onnx soundfile\n"
                "   Download model+voice from: https://github.com/nazarialice/kokoro-onnx"
            )
            self._fallback_to_pyttsx3()
            return

        model_path = KOKORO_MODEL_PATH
        voice_path = KOKORO_VOICE_PATH

        if not model_path or not Path(model_path).exists():
            print(
                "⚠️  KOKORO_MODEL_PATH not set or file missing; falling back to pyttsx3 TTS.\n"
                f"   Set KOKORO_MODEL_PATH in config.py to a kokoro-v1.0.onnx file.\n"
                "   Download from: https://github.com/nazarialice/kokoro-onnx/releases"
            )
            self._fallback_to_pyttsx3()
            return

        if not voice_path or not Path(voice_path).exists():
            print(
                "⚠️  KOKORO_VOICE_PATH not set or file missing; falling back to pyttsx3 TTS.\n"
                f"   Set KOKORO_VOICE_PATH in config.py to a voice .bin/.pt file.\n"
                "   Download from: https://github.com/nazarialice/kokoro-onnx/tree/main/voices"
            )
            self._fallback_to_pyttsx3()
            return

        try:
            self._kokoro = KModel(model_path, voice_path)
            print(f"✅ Kokoro TTS initialized: model={model_path}, voice={voice_path}")
        except Exception as exc:
            print(f"⚠️  kokoro initialization failed ({exc}); falling back to pyttsx3 TTS.")
            self._fallback_to_pyttsx3()

    def _fallback_to_pyttsx3(self) -> None:
        """Fall back to pyttsx3 backend when kokoro is unavailable."""
        try:
            import pyttsx3  # type: ignore
            self.backend = "pyttsx3"
            self._pyttsx3 = pyttsx3
            print("✅ Fallback TTS (pyttsx3) ready.")
        except ImportError:
            self.enabled = False
            print("⚠️  pyttsx3 not installed either; TTS disabled. No audio will be generated.")

    def _synthesize_kokoro(self, text: str, output_path: Path, voice: str | None) -> Path | None:
        """Synthesize using kokoro-onnx (high-quality local TTS, works on Linux without GPU)."""
        if self._kokoro is None:
            return None

        try:
            import soundfile as sf  # type: ignore
        except ImportError:
            print("⚠️  kokoro backend requires soundfile: pip install soundfile")
            return None

        try:
            # kokoro-onnx KModel.generate returns (audio_array, sample_rate)
            audio, sample_rate = self._kokoro.generate(
                text,
                voice=voice or TTS_VOICE or "default",
                speed=KOKORO_SPEED,
                lang=KOKORO_LANG,
            )
            sf.write(str(output_path), audio, sample_rate)
            return output_path
        except Exception as exc:  # pragma: no cover - TTS errors are non-fatal
            print(f"⚠️  kokoro synthesis failed: {exc}")
            return None

    def synthesize_scenes(self, scenes: list[dict]) -> list[dict]:
        """Add an ``audio_path`` field to each scene dict with synthesized audio.

        Returns the updated list of scene dicts.
        """
        if not self.enabled:
            return scenes

        for i, scene in enumerate(scenes):
            narration = scene.get("narration", "")
            if not narration:
                continue
            audio_path = TTS_OUTPUT_DIR / f"scene_{i:03d}.mp3"
            saved = self.synthesize(narration, output_path=audio_path, voice=TTS_VOICE)
            if saved:
                scene["audio_path"] = str(saved)
                scene["audio_available"] = True
            else:
                scene["audio_available"] = False
        return scenes


# Module-level singleton
tts_client = TTSClient()