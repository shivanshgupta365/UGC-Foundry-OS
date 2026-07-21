from sqlalchemy import select

from .database import SessionLocal, create_schema
from .models import (
    ApplicationSetting,
    AudienceSegment,
    AutomationRule,
    Brand,
    Campaign,
    ContentProject,
    CreatorProfile,
    FeatureFlag,
    LibraryRecord,
    Offer,
    Product,
    ProviderConfiguration,
    RenderTemplate,
    UserProfile,
)

VIDEO_TEMPLATES = [
    ("UGC testimonial-style advertisement", "ugc-testimonial"),
    ("UGC problem-solution video", "ugc-problem-solution"),
    ("UGC product demonstration", "ugc-product-demo"),
    ("AI presenter with B-roll", "ai-presenter"),
    ("Faceless narrated reel", "faceless-reel"),
    ("Cinematic storytelling reel", "cinematic-story"),
    ("Screen-demo reel", "screen-demo"),
    ("Slideshow/listicle reel", "slideshow-listicle"),
]

POST_TEMPLATES = [
    ("Educational carousel", "educational-carousel"),
    ("Product carousel", "product-carousel"),
    ("Framework infographic", "framework-infographic"),
    ("Quote or insight post", "quote-post"),
    ("Story sequence", "story-sequence"),
]


def ensure_seeded() -> None:
    create_schema()
    with SessionLocal() as db:
        if db.scalar(select(Brand.id).limit(1)):
            return

        user = UserProfile(
            name="Foundry Operator",
            preferences={
                "preferred_platforms": ["Instagram", "TikTok", "YouTube Shorts"],
                "caption_style": "foundry-bold",
                "render_quality": "PREVIEW",
                "music_volume": 0.16,
            },
        )
        db.add(user)

        brand_a = Brand(
            name="Operator AI",
            description="Useful AI, business and productivity systems for ambitious professionals.",
            target_countries=["US", "CA", "UK", "AU"],
            voice=["intelligent", "direct", "modern", "specific", "credible", "non-hype"],
            banned_phrases=["guaranteed income", "effortless millions", "secret loophole"],
            visual_style={
                "colors": ["#F2FF74", "#11120F", "#F4F1E8", "#FF6B4A"],
                "typography": "editorial grotesk",
                "motion": "precise, kinetic, restrained",
            },
            cta_rules={"primary": "Get the workflow", "secondary": "Save this system"},
            compliance_rules={"claims_require_evidence": True, "synthetic_actor_disclosure": True},
        )
        brand_b = Brand(
            name="Odd Hours",
            description="Cinematic stories about hidden history, business, technology and mysteries.",
            target_countries=["US", "CA", "UK", "AU"],
            voice=["cinematic", "curious", "fast-paced", "credible", "highly visual"],
            banned_phrases=["they do not want you to know", "100% proof"],
            visual_style={
                "colors": ["#D8FF4F", "#0B0D11", "#D7D2C8", "#6874FF"],
                "typography": "cinematic condensed",
                "motion": "layered documentary tension",
            },
            cta_rules={"primary": "Follow for the next story"},
            compliance_rules={"never_deliberately_mislead": True},
        )
        db.add_all([brand_a, brand_b])
        db.flush()

        audiences = [
            AudienceSegment(
                brand_id=brand_a.id,
                name="US knowledge workers",
                demographics={"age": "22-40", "roles": ["operator", "manager", "analyst"]},
                geography=["US"],
                pains=["repetitive office work", "tool overload", "slow execution"],
                desired_outcomes=["save time", "ship faster", "increase leverage"],
                objections=["AI output feels generic", "setup takes too long"],
                platforms=["Instagram", "TikTok", "YouTube Shorts"],
                language_style="clear US English; practical and specific",
            ),
            AudienceSegment(
                brand_id=brand_a.id,
                name="Solo founders",
                demographics={"age": "24-44", "roles": ["founder", "freelancer"]},
                geography=["US", "UK"],
                pains=["too many manual GTM tasks", "limited team capacity"],
                desired_outcomes=["operate like a larger team", "launch consistently"],
                objections=["automation will be brittle"],
                platforms=["Instagram", "YouTube Shorts"],
                language_style="direct, business-aware and skeptical of hype",
            ),
            AudienceSegment(
                brand_id=brand_a.id,
                name="AI-curious creators",
                demographics={"age": "20-38", "roles": ["creator", "marketer"]},
                geography=["US", "CA", "AU"],
                pains=["content production takes too long"],
                desired_outcomes=["publish more without quality loss"],
                objections=["AI content feels synthetic"],
                platforms=["Instagram", "TikTok"],
                language_style="creator-native but credible",
            ),
            AudienceSegment(
                brand_id=brand_b.id,
                name="Curious professionals",
                demographics={"age": "24-45"},
                geography=["US", "UK"],
                pains=["shallow educational content"],
                desired_outcomes=["learn surprising stories quickly"],
                objections=["clickbait is misleading"],
                platforms=["Instagram", "TikTok", "YouTube Shorts"],
                language_style="cinematic, concise and evidence-aware",
            ),
            AudienceSegment(
                brand_id=brand_b.id,
                name="Future-tech viewers",
                demographics={"age": "18-40"},
                geography=["US", "CA"],
                pains=["technology coverage lacks context"],
                desired_outcomes=["understand what changes next"],
                objections=["future predictions are overconfident"],
                platforms=["TikTok", "YouTube Shorts"],
                language_style="fast-paced, visual, appropriately uncertain",
            ),
            AudienceSegment(
                brand_id=brand_b.id,
                name="Business-story fans",
                demographics={"age": "22-44"},
                geography=["US"],
                pains=["business content feels dry"],
                desired_outcomes=["understand the decisions behind outcomes"],
                objections=["founder mythology hides facts"],
                platforms=["Instagram", "YouTube Shorts"],
                language_style="story-first with documented facts",
            ),
        ]
        db.add_all(audiences)
        db.flush()

        product_a = Product(
            brand_id=brand_a.id,
            name="AI Workflow Template Pack",
            description="A practical pack of reusable AI workflows for repetitive office work.",
            category="digital templates",
            problem_solved="Repetitive office work consumes time that should go to judgment and execution.",
            features=["12 reusable workflows", "copy-ready prompts", "setup checklists"],
            benefits=["faster recurring work", "more consistent output", "less tool switching"],
            differentiators=["role-specific", "implementation-first", "non-hype"],
            approved_claims=["Includes 12 reusable workflows", "Designed for common office tasks"],
            disallowed_claims=["Guaranteed to save 20 hours", "Guaranteed income"],
            landing_page_url="https://example.com/workflows",
        )
        product_b = Product(
            brand_id=brand_b.id,
            name="Hidden Systems Story Collection",
            description="A premium collection of documented business and technology stories.",
            category="digital book",
            problem_solved="Interesting stories are often fragmented or stripped of context.",
            features=["20 documented stories", "source notes", "visual timelines"],
            benefits=["learn quickly", "retain key turning points"],
            differentiators=["evidence-linked", "cinematic structure"],
            approved_claims=["Contains 20 documented stories"],
            disallowed_claims=["Reveals suppressed secrets"],
            landing_page_url="https://example.com/stories",
        )
        db.add_all([product_a, product_b])
        db.flush()

        offer_a = Offer(
            product_id=product_a.id,
            name="Workflow starter pack",
            description="Download the starter pack and implementation checklist.",
            price=29,
            cta="Get the workflow pack",
            destination_url=product_a.landing_page_url,
        )
        offer_b = Offer(
            product_id=product_b.id,
            name="Story collection launch",
            description="Join the launch list for the first edition.",
            price=19,
            cta="Join the story list",
            destination_url=product_b.landing_page_url,
        )
        db.add_all([offer_a, offer_b])
        db.flush()

        for record_type, names in {
            "CONTENT_PILLAR": [
                "AI tools and workflows",
                "Startup and business stories",
                "Productivity, career and income leverage",
                "Hidden history",
                "Business and billionaire stories",
                "Future technology and unusual events",
            ],
            "CTA": ["Get the workflow", "Save this system", "Follow for the next story"],
            "FUNNEL_STAGE": ["Awareness", "Consideration", "Conversion", "Retention"],
            "PROOF_POINT": ["Product screenshots", "Documented source", "Operator demonstration"],
        }.items():
            for name in names:
                db.add(LibraryRecord(record_type=record_type, name=name, description=name))

        db.add_all(
            [
                CreatorProfile(
                    name="Maya - systems operator",
                    creator_type="SYNTHETIC_CREATOR",
                    presentation_style="calm desk-side product demonstration",
                    voice="coral",
                    accent="US neutral",
                    energy_level="clear and confident",
                    appearance="late-20s professional; non-identifiable synthetic profile",
                    wardrobe="neutral smart-casual",
                    setting="bright home office",
                    disclosure_required=True,
                    permission_reference="synthetic-profile-v1",
                ),
                CreatorProfile(
                    name="Voice-only narrator",
                    creator_type="VOICEOVER_ONLY",
                    presentation_style="faceless product walkthrough",
                    voice="coral",
                    disclosure_required=True,
                    permission_reference="generated-voice-disclosure",
                ),
            ]
        )

        for name, slug in VIDEO_TEMPLATES:
            db.add(
                RenderTemplate(
                    name=name,
                    slug=slug,
                    template_type="VIDEO",
                    config={"width": 1080, "height": 1920, "fps": 30, "codec": "h264"},
                )
            )
        for name, slug in POST_TEMPLATES:
            db.add(
                RenderTemplate(
                    name=name,
                    slug=slug,
                    template_type="POST",
                    config={"width": 1080, "height": 1350, "format": "png"},
                )
            )

        db.add_all(
            [
                ProviderConfiguration(
                    name="Local Open Models",
                    provider_type="local",
                    enabled=True,
                    base_url="http://127.0.0.1:11434/v1",
                    capabilities=["text", "structured", "image", "video", "tts", "stt", "embeddings", "vision", "moderation"],
                    config={
                        "locality": "LOCAL",
                        "paid": False,
                        "models": {
                            "text_and_vision": "Qwen3.5-4B Q4_K_M",
                            "embeddings": "Qwen3-Embedding-0.6B Q8_0",
                            "image": "SDXL Turbo FP16",
                            "video": "LTX-Video 2B 0.9.8 distilled FP8",
                            "stt": "faster-whisper-small.en",
                            "tts": "Piper en_US-lessac-medium",
                        },
                    },
                ),
                ProviderConfiguration(
                    name="Deterministic Mock",
                    provider_type="mock",
                    enabled=True,
                    capabilities=[
                        "text",
                        "structured",
                        "image",
                        "video",
                        "avatar",
                        "tts",
                        "stt",
                        "embeddings",
                        "vision",
                        "research",
                        "moderation",
                    ],
                    config={"locality": "MOCK", "paid": False},
                ),
                ProviderConfiguration(
                    name="OpenAI",
                    provider_type="openai",
                    enabled=False,
                    secret_reference="keychain://ugc-foundry-os/openai",
                    capabilities=["text", "structured", "image", "tts", "stt", "embeddings", "vision", "moderation"],
                    config={"locality": "CLOUD", "paid": True},
                ),
                ProviderConfiguration(
                    name="FastRouter",
                    provider_type="fastrouter",
                    enabled=False,
                    secret_reference="keychain://ugc-foundry-os/fastrouter",
                    base_url="https://api.fastrouter.ai/api/v1",
                    capabilities=["text", "structured", "vision", "research"],
                    config={"locality": "CLOUD", "paid": True},
                ),
                ProviderConfiguration(
                    name="Codex Power Mode",
                    provider_type="codex-cli",
                    enabled=False,
                    base_url="local://codex-cli",
                    capabilities=["campaign_strategy", "research_brief", "creative_review", "winner_variations"],
                    config={
                        "locality": "DEVELOPMENT_TOOLING",
                        "paid": "Not part of production runtime",
                        "operator_opt_in": False,
                        "sandbox": "read-only",
                        "default_provider": False,
                    },
                ),
            ]
        )

        db.add_all(
            [
                FeatureFlag(key="direct_social_publishing", enabled=False, description="Requires explicit operator opt-in"),
                FeatureFlag(key="paid_avatar_provider", enabled=False, description="No vendor selected"),
                FeatureFlag(key="codex_power_mode", enabled=False, description="Development tooling only"),
                ApplicationSetting(key="provider_mode", value={"mode": "LOCAL_ONLY"}),
                ApplicationSetting(key="budgets", value={"daily_usd": 10, "project_usd": 5}),
                AutomationRule(
                    name="Replenish campaign backlog",
                    trigger_type="BACKLOG_BELOW",
                    conditions={"approved_ideas_below": 10},
                    actions=[{"type": "GENERATE_IDEAS", "count": 20}],
                ),
                AutomationRule(
                    name="Create winner variations",
                    trigger_type="COMPLETION_RATE_ABOVE_MEDIAN",
                    conditions={"percent_above_median": 30},
                    actions=[{"type": "GENERATE_VARIATIONS", "count": 5}],
                ),
            ]
        )

        campaign = Campaign(
            brand_id=brand_a.id,
            product_id=product_a.id,
            audience_id=audiences[0].id,
            offer_id=offer_a.id,
            name="Reclaim five hours from repetitive office work",
            goal="Email capture",
            funnel_stage="Consideration",
            pain_or_desire="Repetitive office work",
            cta=offer_a.cta,
            hypothesis="A concrete before-and-after workflow will outperform a generic AI-tools list on saves and link clicks.",
            platforms=["Instagram", "TikTok", "YouTube Shorts"],
            formats=["ugc-problem-solution", "screen-demo", "educational-carousel"],
        )
        db.add(campaign)
        db.flush()
        db.add(
            ContentProject(
                campaign_id=campaign.id,
                name="Stop rebuilding the same office workflow",
                format="ugc-problem-solution",
                platform="Instagram",
                state="DRAFT",
                content_declaration="DEMONSTRATION",
            )
        )
        db.commit()


def main() -> None:
    ensure_seeded()
    print("UGC Foundry OS seed data is ready.")


if __name__ == "__main__":
    main()
