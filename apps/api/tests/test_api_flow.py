from fastapi.testclient import TestClient


def _first(client: TestClient, endpoint: str):
    response = client.get(endpoint)
    assert response.status_code == 200, response.text
    return response.json()["items"][0]


def test_seeded_command_centre_and_local_stack(client: TestClient):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["provider_mode"] == "MOCK"

    brands = client.get("/api/brands").json()["items"]
    assert {brand["name"] for brand in brands} == {"Operator AI", "Odd Hours"}
    assert len(client.get("/api/renders/templates").json()["items"]) == 8
    assert len(client.get("/api/posts/templates").json()["items"]) == 5

    codex = client.get("/api/codex/status")
    assert codex.status_code == 200
    assert codex.json()["sandbox"] == "read-only"


def test_quick_create_generation_and_content_invariant(client: TestClient):
    brand = _first(client, "/api/brands")
    products = client.get(f"/api/products?brand_id={brand['id']}").json()["items"]
    audiences = client.get(f"/api/audiences?brand_id={brand['id']}").json()["items"]
    offers = client.get(f"/api/offers?product_id={products[0]['id']}").json()["items"]
    payload = {
        "brand_id": brand["id"],
        "product_id": products[0]["id"],
        "audience_id": audiences[0]["id"],
        "offer_id": offers[0]["id"],
        "goal": "Email capture",
        "funnel_stage": "Consideration",
        "pain_or_desire": "Repetitive office work",
        "platforms": ["Instagram"],
        "formats": ["ugc-problem-solution", "screen-demo", "educational-carousel"],
        "style": "credible, direct, creator-native",
        "variations": 3,
    }
    created = client.post("/api/campaigns/quick-create", json=payload)
    assert created.status_code == 201, created.text
    campaign = created.json()["campaign"]
    projects = created.json()["projects"]
    assert len(projects) == 3
    assert all(campaign[key] for key in ("brand_id", "audience_id", "product_id", "offer_id", "cta", "hypothesis"))

    generated = client.post(f"/api/projects/{projects[0]['id']}/generate")
    assert generated.status_code == 200, generated.text
    assert generated.json()["provider"] == "mock"
    assert generated.json()["paid"] is False

    detail = client.get(f"/api/projects/{projects[0]['id']}").json()
    assert detail["project"]["state"] == "ASSET_PREPARATION"
    assert len(detail["ideas"]) >= 3
    assert len(detail["hooks"]) >= 3
    assert detail["script"]["word_count"] > 0
    assert 25 <= detail["storyboard"]["duration_seconds"] <= 40
    assert len(detail["platform_variants"]) == 3

    ready = client.post(
        f"/api/projects/{projects[0]['id']}/transition",
        json={"target_state": "READY_TO_RENDER", "reason": "test asset readiness"},
    )
    assert ready.status_code == 200, ready.text


def test_invalid_state_transition_is_guarded(client: TestClient):
    project = _first(client, "/api/projects")
    response = client.post(
        f"/api/projects/{project['id']}/transition",
        json={"target_state": "APPROVED", "reason": "invalid leap"},
    )
    assert response.status_code == 409
