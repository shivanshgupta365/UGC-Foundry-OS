import pytest
from pydantic import ValidationError

from ugc_foundry.local_media import LocalMediaProvider
from ugc_foundry.schemas import LocalVideoRequest


def test_default_ltx_workflow_is_typed_and_prompt_safe():
    request = LocalVideoRequest(
        prompt='A creator says "watch this" while a camera moves through a detailed workflow demo.',
        width=512,
        height=320,
        frames=49,
        seed=73,
    )
    workflow = LocalMediaProvider().default_ltx_workflow(**request.model_dump())
    assert workflow["3"]["inputs"]["text"] == request.prompt
    assert workflow["5"]["inputs"]["width"] == 512
    assert workflow["5"]["inputs"]["length"] == 49
    assert workflow["9"]["inputs"]["noise_seed"] == 73
    assert workflow["11"]["class_type"] == "SaveWEBM"


def test_ltx_shape_guard_rejects_invalid_frame_count():
    with pytest.raises(ValidationError):
        LocalVideoRequest(prompt="A sufficiently detailed local video generation prompt.", frames=50)
