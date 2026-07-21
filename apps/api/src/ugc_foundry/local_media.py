import json
import time
import uuid
import wave
from collections.abc import Callable
from pathlib import Path
from threading import RLock, Semaphore
from typing import Any

import httpx

from .config import Settings, get_settings


class LocalModelUnavailable(RuntimeError):
    pass


class LocalMediaProvider:
    """Runs free, open-weight media models locally; no cloud fallback is hidden here."""

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    _model_lock = RLock()
    _gpu_slots = Semaphore(1)
    _image_pipeline: Any = None
    _image_device: str | None = None
    _piper_voice: Any = None
    _whisper_model: Any = None

    def readiness(self) -> dict[str, Any]:
        return {
            "text": {
                "model": "Qwen3.5-4B Q4_K_M",
                "installed": self.settings.local_text_model_path.is_file(),
                "endpoint": self.settings.local_openai_base_url,
            },
            "vision": {
                "model": "Qwen3.5-4B vision projector",
                "installed": self.settings.local_vision_projector_path.is_file(),
            },
            "embeddings": {
                "model": "Qwen3-Embedding-0.6B Q8_0",
                "installed": self.settings.local_embedding_model_path.is_file(),
            },
            "image": {
                "model": "SDXL Turbo FP16",
                "installed": self.settings.local_image_model_path.is_file(),
            },
            "video": {
                "model": "LTX-Video 2B 0.9.8 distilled FP8",
                "installed": self.settings.local_video_model_path.is_file()
                and self.settings.local_video_text_encoder_path.is_file(),
                "checkpoint_installed": self.settings.local_video_model_path.is_file(),
                "text_encoder_installed": self.settings.local_video_text_encoder_path.is_file(),
            },
            "speech_to_text": {
                "model": "faster-whisper-small.en",
                "installed": self.settings.local_stt_model_path.is_dir(),
            },
            "text_to_speech": {
                "model": "Piper en_US-lessac-medium",
                "installed": self.settings.local_tts_model_path.is_file(),
            },
        }

    def generate_image(
        self,
        prompt: str,
        output: Path,
        width: int = 768,
        height: int = 1024,
        seed: int = 42,
        cancel_check: Callable[[], bool] | None = None,
    ) -> Path:
        if not self.settings.local_image_model_path.is_file():
            raise LocalModelUnavailable("SDXL Turbo checkpoint is not installed")
        try:
            import torch
            from diffusers import StableDiffusionXLPipeline
        except ImportError as error:
            raise LocalModelUnavailable("Install the API local-media extra to run SDXL Turbo") from error
        device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
        dtype = torch.float16 if device in {"cuda", "mps"} else torch.float32
        with self._model_lock:
            if self.__class__._image_pipeline is None:
                pipeline = StableDiffusionXLPipeline.from_single_file(
                    str(self.settings.local_image_model_path),
                    torch_dtype=dtype,
                    use_safetensors=True,
                )
                pipeline.to(device)
                self.__class__._image_pipeline = pipeline
                self.__class__._image_device = device
            pipeline = self.__class__._image_pipeline
        with self._gpu_slots:
            def cancellation_callback(_pipeline: Any, _step: int, _timestep: Any, callback_kwargs: dict[str, Any]):
                if cancel_check and cancel_check():
                    raise RuntimeError("Local image generation cancelled by operator")
                return callback_kwargs

            image = pipeline(
                prompt=prompt,
                num_inference_steps=2,
                guidance_scale=0.0,
                width=width,
                height=height,
                generator=torch.Generator(device=self.__class__._image_device).manual_seed(seed),
                callback_on_step_end=cancellation_callback,
            ).images[0]
        output.parent.mkdir(parents=True, exist_ok=True)
        image.save(output)
        return output

    def synthesize_speech(
        self,
        text: str,
        output: Path,
        cancel_check: Callable[[], bool] | None = None,
    ) -> Path:
        if not self.settings.local_tts_model_path.is_file():
            raise LocalModelUnavailable("Piper en_US-lessac-medium voice is not installed")
        try:
            from piper import PiperVoice
        except ImportError as error:
            raise LocalModelUnavailable("Install the API local-media extra to run Piper") from error
        output.parent.mkdir(parents=True, exist_ok=True)
        with self._model_lock:
            if self.__class__._piper_voice is None:
                self.__class__._piper_voice = PiperVoice.load(str(self.settings.local_tts_model_path))
            voice = self.__class__._piper_voice
        if cancel_check and cancel_check():
            raise RuntimeError("Local narration generation cancelled by operator")
        with wave.open(str(output), "wb") as wav_file:
            voice.synthesize_wav(text, wav_file)
        if cancel_check and cancel_check():
            output.unlink(missing_ok=True)
            raise RuntimeError("Local narration generation cancelled by operator")
        if not output.is_file() or output.stat().st_size == 0:
            raise RuntimeError("Piper did not produce an audio file")
        return output

    def transcribe(
        self,
        source: Path,
        cancel_check: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        if not self.settings.local_stt_model_path.is_dir():
            raise LocalModelUnavailable("faster-whisper-small.en is not installed")
        try:
            import torch
            from faster_whisper import WhisperModel
        except ImportError as error:
            raise LocalModelUnavailable("Install the API local-media extra to run faster-whisper") from error
        device = "cuda" if torch.cuda.is_available() else "cpu"
        compute_type = "int8_float16" if device == "cuda" else "int8"
        with self._model_lock:
            if self.__class__._whisper_model is None:
                self.__class__._whisper_model = WhisperModel(
                    str(self.settings.local_stt_model_path), device=device, compute_type=compute_type
                )
            model = self.__class__._whisper_model
        with self._gpu_slots:
            segments, info = model.transcribe(str(source), word_timestamps=True)
        words = []
        text_parts = []
        for segment in segments:
            if cancel_check and cancel_check():
                raise RuntimeError("Local caption alignment cancelled by operator")
            text_parts.append(segment.text.strip())
            for word in segment.words or []:
                words.append(
                    {
                        "text": word.word.strip(),
                        "start": float(word.start),
                        "end": float(word.end),
                        "confidence": float(word.probability),
                    }
                )
        return {"text": " ".join(text_parts), "language": info.language, "words": words}

    def submit_comfy_workflow(self, workflow: dict[str, Any]) -> str:
        """Submit an operator-selected local SDXL/LTX workflow to ComfyUI."""
        try:
            response = httpx.post(
                f"{self.settings.comfyui_base_url}/prompt",
                json={"prompt": workflow, "client_id": f"ugc-foundry-{uuid.uuid4()}"},
                timeout=30,
            )
            response.raise_for_status()
            return response.json()["prompt_id"]
        except (httpx.HTTPError, KeyError) as error:
            raise LocalModelUnavailable("ComfyUI is not ready at the configured local endpoint") from error

    def wait_for_comfy_output(
        self,
        prompt_id: str,
        timeout_seconds: int = 1800,
        cancel_check: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        started = time.monotonic()
        while time.monotonic() - started < timeout_seconds:
            if cancel_check and cancel_check():
                self.cancel_comfy_prompt(prompt_id)
                raise RuntimeError("Local ComfyUI generation cancelled by operator")
            history = self.comfy_history(prompt_id)
            if history:
                return history
            time.sleep(2)
        raise TimeoutError("Local media generation exceeded the configured timeout")

    def cancel_comfy_prompt(self, prompt_id: str) -> None:
        try:
            httpx.post(f"{self.settings.comfyui_base_url}/interrupt", timeout=10)
            httpx.post(
                f"{self.settings.comfyui_base_url}/queue",
                json={"delete": [prompt_id]},
                timeout=10,
            )
        except httpx.HTTPError:
            # Cancellation is best-effort; the durable lease still prevents result adoption.
            pass

    def comfy_history(self, prompt_id: str) -> dict[str, Any] | None:
        try:
            response = httpx.get(f"{self.settings.comfyui_base_url}/history/{prompt_id}", timeout=15)
            response.raise_for_status()
            return response.json().get(prompt_id)
        except httpx.HTTPError as error:
            raise LocalModelUnavailable("ComfyUI history is unavailable") from error

    def download_comfy_output(self, reference: dict[str, Any]) -> bytes:
        try:
            response = httpx.get(
                f"{self.settings.comfyui_base_url}/view",
                params={
                    "filename": reference["filename"],
                    "subfolder": reference.get("subfolder", ""),
                    "type": reference.get("type", "output"),
                },
                timeout=120,
            )
            response.raise_for_status()
            return response.content
        except (httpx.HTTPError, KeyError) as error:
            raise LocalModelUnavailable("ComfyUI output could not be imported") from error

    def load_workflow(self, path: Path, replacements: dict[str, Any]) -> dict[str, Any]:
        workflow = json.loads(path.read_text(encoding="utf-8"))

        def replace(value: Any) -> Any:
            if isinstance(value, dict):
                return {key: replace(item) for key, item in value.items()}
            if isinstance(value, list):
                return [replace(item) for item in value]
            if isinstance(value, str):
                if value.startswith("{{") and value.endswith("}}"):
                    key = value[2:-2]
                    if key in replacements:
                        return replacements[key]
                for key, item in replacements.items():
                    if isinstance(item, str):
                        value = value.replace(f"{{{{{key}}}}}", item)
            return value

        return replace(workflow)

    def default_ltx_workflow(
        self,
        prompt: str,
        negative_prompt: str,
        width: int,
        height: int,
        frames: int,
        fps: float,
        seed: int,
    ) -> dict[str, Any]:
        return self.load_workflow(
            self.settings.resource_root / "prompts/media/ltx-video-2b-t2v-api.json",
            {
                "PROMPT": prompt,
                "NEGATIVE_PROMPT": negative_prompt,
                "WIDTH": width,
                "HEIGHT": height,
                "FRAMES": frames,
                "FPS": fps,
                "SEED": seed,
            },
        )
