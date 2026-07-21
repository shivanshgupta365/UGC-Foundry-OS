import base64
import json
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Literal

from openai import OpenAI
from pydantic import BaseModel, Field

from .config import Settings, get_settings
from .schemas import ProviderResult
from .secrets import SecretStore


class GeneratedIdea(BaseModel):
    title: str
    angle: str
    recommended_format: str
    evidence_requirement: str
    scores: dict[str, float]


class GeneratedHook(BaseModel):
    framework: str
    text: str
    scores: dict[str, float]


class GeneratedSection(BaseModel):
    name: str
    text: str
    purpose: str


class GeneratedScene(BaseModel):
    scene_number: int
    duration_seconds: float
    narration: str
    on_screen_text: str
    visual_description: str
    camera_motion: str
    transition: str


class GeneratedBundle(BaseModel):
    ideas: list[GeneratedIdea] = Field(min_length=3, max_length=8)
    hooks: list[GeneratedHook] = Field(min_length=3, max_length=12)
    script_title: str
    script_sections: list[GeneratedSection] = Field(min_length=4, max_length=10)
    storyboard: list[GeneratedScene] = Field(min_length=4, max_length=12)
    platform_metadata: dict[str, dict[str, Any]]


class AIProvider(ABC):
    name: str
    model: str
    locality: Literal["LOCAL", "CLOUD", "MOCK"]
    paid: bool

    @abstractmethod
    def generate_bundle(self, context: dict[str, Any]) -> ProviderResult[GeneratedBundle]: ...


def _scores(seed: float) -> dict[str, float]:
    return {
        "audience_fit": round(min(9.8, seed + 0.4), 1),
        "brand_fit": round(min(9.8, seed + 0.2), 1),
        "novelty": round(min(9.5, seed - 0.4), 1),
        "product_relevance": round(min(9.9, seed + 0.6), 1),
        "monetization": round(min(9.6, seed + 0.1), 1),
        "hook_potential": round(min(9.9, seed + 0.5), 1),
    }


class MockProvider(AIProvider):
    name = "mock"
    model = "deterministic-foundry-v1"
    locality = "MOCK"
    paid = False

    def generate_bundle(self, context: dict[str, Any]) -> ProviderResult[GeneratedBundle]:
        started = time.perf_counter()
        pain = context["pain_or_desire"]
        product = context["product_name"]
        cta = context["cta"]
        content_format = context["format"]
        variation = context.get("controlled_variant") or {}
        variation_axis = variation.get("axis")
        variation_value = variation.get("value")
        primary_hook = (
            str(variation_value)
            if variation_axis == "hook" and variation_value
            else "Stop rebuilding the same workflow from a blank page."
        )
        effective_cta = (
            str(variation_value) if variation_axis == "cta" and variation_value else cta
        )
        opening_visual = {
            "result-first-screen": "Open on the finished product result, then pull back to the workflow.",
            "problem-montage": "Open on a rapid montage of repeated manual work and cluttered tabs.",
            "creator-confession": "Creator at desk closes a cluttered document and looks directly to camera.",
        }.get(
            str(variation_value),
            "Creator at desk closes a cluttered document and looks to camera.",
        )
        bundle = GeneratedBundle(
            ideas=[
                GeneratedIdea(
                    title=f"The invisible tax of {pain.lower()}",
                    angle=f"Show the repeated manual workflow, then replace it with one {product} system.",
                    recommended_format=content_format,
                    evidence_requirement="Use a real screen capture and only approved product claims.",
                    scores=_scores(8.8),
                ),
                GeneratedIdea(
                    title="One workflow, before and after",
                    angle="Split the story between the old multi-step process and the reusable system.",
                    recommended_format="screen-demo",
                    evidence_requirement="Use operator-recorded product footage.",
                    scores=_scores(8.4),
                ),
                GeneratedIdea(
                    title="Stop rebuilding work you already solved",
                    angle="Teach a reusable framework first, then connect the product as implementation support.",
                    recommended_format="educational-carousel",
                    evidence_requirement="No external claim required; demonstrate the framework.",
                    scores=_scores(8.1),
                ),
            ],
            hooks=[
                GeneratedHook(
                    framework="pattern-interruption",
                    text=primary_hook,
                    scores={"clarity": 9.2, "specificity": 8.9, "curiosity": 9.1, "credibility": 9.3, "platform_fit": 9.0},
                ),
                GeneratedHook(
                    framework="warning",
                    text="Stop rebuilding the same workflow from a blank page.",
                    scores={"clarity": 9.5, "specificity": 8.7, "curiosity": 8.5, "credibility": 9.4, "platform_fit": 9.1},
                ),
                GeneratedHook(
                    framework="result-first",
                    text="I turned a recurring 12-step task into one reusable AI workflow.",
                    scores={"clarity": 9.0, "specificity": 9.4, "curiosity": 9.2, "credibility": 8.6, "platform_fit": 9.3},
                ),
                GeneratedHook(
                    framework="contrarian",
                    text="The best AI tool is not another app. It is a workflow you can run twice.",
                    scores={"clarity": 8.8, "specificity": 8.4, "curiosity": 9.5, "credibility": 9.0, "platform_fit": 9.2},
                ),
            ],
            script_title="Stop rebuilding the same work",
            script_sections=[
                GeneratedSection(name="Hook", text=primary_hook, purpose="Pattern interruption"),
                GeneratedSection(name="Problem", text=f"Every week, {pain.lower()} steals attention before the important work even starts.", purpose="Make the pain concrete"),
                GeneratedSection(name="Failed alternative", text="Saving one more prompt does not fix it. The inputs, checks, and output format still live in your head.", purpose="Handle the common workaround"),
                GeneratedSection(name="Demonstration", text=f"This {product} turns the whole job into a reusable sequence: add the source, run the steps, review the result, and save the finished workflow.", purpose="Demonstrate the product without unsupported outcomes"),
                GeneratedSection(name="Benefit", text="The value is not magic. It is consistency: the next run starts from a working system instead of zero.", purpose="Credible outcome"),
                GeneratedSection(name="CTA", text=effective_cta, purpose="Conversion"),
            ],
            storyboard=[
                GeneratedScene(scene_number=1, duration_seconds=4, narration=primary_hook, on_screen_text="STOP STARTING FROM ZERO", visual_description=opening_visual, camera_motion="quick push-in", transition="hard cut"),
                GeneratedScene(scene_number=2, duration_seconds=5, narration=f"Every week, {pain.lower()} steals attention before the important work starts.", on_screen_text="THE REPEAT-WORK TAX", visual_description="Fast montage of copied notes, tabs, and repetitive checklists.", camera_motion="handheld crop moves", transition="whip"),
                GeneratedScene(scene_number=3, duration_seconds=5, narration="Saving one more prompt does not fix a workflow that only exists in your head.", on_screen_text="A PROMPT IS NOT A SYSTEM", visual_description="Prompt document on screen with disconnected steps highlighted.", camera_motion="screen zoom", transition="cut"),
                GeneratedScene(scene_number=4, duration_seconds=7, narration=f"The {product} puts the inputs, steps, checks, and final format into one reusable sequence.", on_screen_text="INPUT → RUN → REVIEW → REUSE", visual_description="Product screen demonstration with four workflow stages.", camera_motion="guided cursor zoom", transition="match cut"),
                GeneratedScene(scene_number=5, duration_seconds=5, narration="The next run starts from a working system instead of zero.", on_screen_text="RUN IT AGAIN. BETTER.", visual_description="Clean before-and-after comparison of old and new workflow.", camera_motion="split-screen reveal", transition="wipe"),
                GeneratedScene(scene_number=6, duration_seconds=4, narration=effective_cta, on_screen_text=effective_cta.upper(), visual_description="Product pack and CTA card with disclosure line.", camera_motion="slow push-in", transition="fade"),
            ],
            platform_metadata={
                "Instagram": {"caption": f"Your recurring work needs a system, not another blank document. {effective_cta}", "hashtags": ["#AIWorkflow", "#ProductivitySystems", "#FutureOfWork"], "alt_text": "A creator demonstrates turning a repetitive office task into a reusable AI workflow."},
                "TikTok": {"caption": f"A prompt is not a system. {effective_cta}", "hashtags": ["#WorkTok", "#AITools", "#Workflow"]},
                "YouTube Shorts": {"title": "Stop rebuilding the same office workflow", "description": f"A practical before-and-after workflow demonstration. {effective_cta}", "hashtags": ["#Shorts", "#AI", "#Productivity"]},
            },
        )
        return ProviderResult(
            provider=self.name,
            model=self.model,
            locality=self.locality,
            paid=self.paid,
            latency_ms=int((time.perf_counter() - started) * 1000),
            estimated_cost=0,
            prompt_version="campaign-bundle-v1",
            output=bundle,
        )


class OpenAIProvider(AIProvider):
    name = "openai"
    locality = "CLOUD"
    paid = True

    def __init__(self, api_key: str, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model = self.settings.openai_text_model
        self.client = OpenAI(api_key=api_key)

    def generate_bundle(self, context: dict[str, Any]) -> ProviderResult[GeneratedBundle]:
        started = time.perf_counter()
        response = self.client.responses.parse(
            model=self.model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "You are UGC Foundry OS. Produce credible, specific creator-native campaign content. "
                        "Never invent testimonials, customer identities, results, or evidence. Use only supplied "
                        "approved claims. Build a 25-40 second script and storyboard. Return the requested schema."
                    ),
                },
                {"role": "user", "content": json.dumps(context, ensure_ascii=True)},
            ],
            text_format=GeneratedBundle,
        )
        if response.output_parsed is None:
            raise RuntimeError("OpenAI returned no structured campaign bundle")
        usage = getattr(response, "usage", None)
        input_tokens = getattr(usage, "input_tokens", 0) if usage else 0
        output_tokens = getattr(usage, "output_tokens", 0) if usage else 0
        estimate = (input_tokens * 0.0000025) + (output_tokens * 0.000015)
        return ProviderResult(
            provider=self.name,
            model=self.model,
            locality=self.locality,
            paid=self.paid,
            latency_ms=int((time.perf_counter() - started) * 1000),
            estimated_cost=round(estimate, 6),
            prompt_version="campaign-bundle-v1",
            output=response.output_parsed,
        )

    def generate_image(self, prompt: str, output: Path) -> Path:
        result = self.client.images.generate(model=self.settings.openai_image_model, prompt=prompt)
        output.write_bytes(base64.b64decode(result.data[0].b64_json or ""))
        return output

    def synthesize_speech(self, text: str, output: Path, voice: str = "coral") -> Path:
        with self.client.audio.speech.with_streaming_response.create(
            model=self.settings.openai_tts_model,
            voice=voice,
            input=text,
            instructions="Speak naturally, clearly, and with credible creator energy.",
        ) as response:
            response.stream_to_file(output)
        return output

    def transcribe(self, source: Path) -> str:
        with source.open("rb") as audio:
            transcript = self.client.audio.transcriptions.create(
                model=self.settings.openai_transcription_model,
                file=audio,
            )
        return transcript.text


class FastRouterProvider(OpenAIProvider):
    name = "fastrouter"

    def __init__(self, api_key: str, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.model = self.settings.fastrouter_text_model
        self.client = OpenAI(api_key=api_key, base_url=self.settings.fastrouter_base_url)


class LocalOpenAIProvider(OpenAIProvider):
    name = "local-openai-compatible"
    locality = "LOCAL"
    paid = False

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        if not self.settings.local_text_model:
            raise RuntimeError("LOCAL_TEXT_MODEL is not configured")
        self.model = self.settings.local_text_model
        self.client = OpenAI(
            api_key=self.settings.local_openai_api_key,
            base_url=self.settings.local_openai_base_url,
        )

    def generate_bundle(self, context: dict[str, Any]) -> ProviderResult[GeneratedBundle]:
        """Use llama.cpp's OpenAI-compatible chat endpoint with a JSON schema grammar."""
        started = time.perf_counter()
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are UGC Foundry OS. Produce credible creator-native campaign content. "
                        "Never invent testimonials, identities, performance results or evidence. "
                        "Return only JSON matching the supplied schema. Build a 25-40 second script."
                    ),
                },
                {"role": "user", "content": json.dumps(context, ensure_ascii=True)},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {
                    "name": "ugc_foundry_bundle",
                    "strict": True,
                    "schema": GeneratedBundle.model_json_schema(),
                },
            },
            temperature=0.35,
        )
        content = response.choices[0].message.content
        if not content:
            raise RuntimeError("Local model returned no structured content")
        bundle = GeneratedBundle.model_validate_json(content)
        return ProviderResult(
            provider=self.name,
            model=self.model,
            locality=self.locality,
            paid=self.paid,
            latency_ms=int((time.perf_counter() - started) * 1000),
            estimated_cost=0,
            prompt_version="campaign-bundle-v1",
            output=bundle,
        )


class ProviderRouter:
    def __init__(self, settings: Settings | None = None, secrets: SecretStore | None = None):
        self.settings = settings or get_settings()
        self.secrets = secrets or SecretStore()

    def resolve(self, capability: str = "structured") -> AIProvider:
        mode = self.settings.provider_mode.upper()
        if mode in {"LOCAL_ONLY", "LOCAL_FIRST"} and self.settings.local_text_model:
            return LocalOpenAIProvider(self.settings)
        fastrouter_key = self.secrets.get("fastrouter") or self.settings.fastrouter_api_key
        openai_key = self.secrets.get("openai") or self.settings.openai_api_key
        if mode == "LOW_COST" and fastrouter_key:
            return FastRouterProvider(fastrouter_key, self.settings)
        if openai_key:
            return OpenAIProvider(openai_key, self.settings)
        if fastrouter_key:
            return FastRouterProvider(fastrouter_key, self.settings)
        return MockProvider()

    def generate_bundle(self, context: dict[str, Any]) -> ProviderResult[GeneratedBundle]:
        provider = self.resolve("structured")
        try:
            return provider.generate_bundle(context)
        except Exception:
            if isinstance(provider, MockProvider):
                raise
            if self.settings.provider_mode.upper() == "LOCAL_ONLY" and self.settings.app_env in {
                "desktop",
                "production",
            }:
                raise
            # One explicit repair/fallback attempt. The result remains labelled MOCK.
            return MockProvider().generate_bundle(context)
