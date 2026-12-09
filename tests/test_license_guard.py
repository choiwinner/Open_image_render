"""라이선스 가드 및 금지 모델 차단 단위 테스트."""

from __future__ import annotations

import pytest

from vizkit.config import Settings
from vizkit.license_guard import (
    BlockedModelError,
    assert_model_allowed,
    is_commercial_image_license,
)
from vizkit.renderers.image_search import SensitiveQueryError, sanitize_search_query


@pytest.mark.parametrize(
    "blocked_model",
    [
        "tencent/Hunyuan3D-2",
        "tencent/HunyuanImage-2.1",
        "briaai/RMBG-2.0",
        "black-forest-labs/FLUX.1-dev",
        "black-forest-labs/FLUX.1-Kontext-dev",
        "stabilityai/stable-diffusion-3.5-large",
        "stabilityai/stable-fast-3d",
        "stabilityai/sv3d",
        "Qwen/Qwen2.5-VL-3B-Instruct",
        "Qwen/Qwen2.5-VL-72B-Instruct",
        "depth-anything/Depth-Anything-V2-Base-hf",
        "depth-anything/Depth-Anything-V2-Large-hf",
        "depth-anything/Depth-Anything-V2-Giant-hf",
        "potrace",
    ],
)
def test_blocked_models_raise_error(blocked_model: str) -> None:
    """상업 이용 불가 또는 한국 지역 제외 모델은 예외로 차단되어야 한다."""
    with pytest.raises(BlockedModelError):
        assert_model_allowed(blocked_model)


@pytest.mark.parametrize(
    "allowed_model",
    [
        "Tongyi-MAI/Z-Image-Turbo",
        "black-forest-labs/FLUX.1-schnell",
        "Qwen/Qwen-Image-Edit",
        "ZhengPeng7/BiRefNet",
        "microsoft/TRELLIS-image-large",
        "depth-anything/Depth-Anything-V2-Small-hf",
        "Qwen/Qwen2.5-VL-7B-Instruct",
        "facebook/sam2.1-hiera-small",
    ],
)
def test_allowed_commercial_models_pass(allowed_model: str) -> None:
    """상업 이용 가능한 허용 모델은 예외 없이 통과해야 한다."""
    assert_model_allowed(allowed_model)


def test_commercial_image_license_filter() -> None:
    """NC/ND 라이선스는 거부하고 CC0/CC-BY/CC-BY-SA는 허용해야 한다."""
    assert is_commercial_image_license("cc0") is True
    assert is_commercial_image_license("by") is True
    assert is_commercial_image_license("CC-BY-4.0") is True
    assert is_commercial_image_license("CC BY-SA 4.0") is True
    assert is_commercial_image_license("Public domain") is True

    assert is_commercial_image_license("by-nc") is False
    assert is_commercial_image_license("CC-BY-NC-4.0") is False
    assert is_commercial_image_license("CC-BY-ND-4.0") is False
    assert is_commercial_image_license("by-nc-sa") is False
    assert is_commercial_image_license("") is False


def test_search_query_blocks_confidential_terms() -> None:
    """검색어에 사내 금칙어가 포함되면 외부 검색이 차단되어야 한다."""
    cfg = Settings()
    assert sanitize_search_query("office data security concept", cfg) == "office data security concept"
    with pytest.raises(SensitiveQueryError):
        sanitize_search_query("대외비 고객사 보고서 배경", cfg)
    with pytest.raises(SensitiveQueryError):
        sanitize_search_query("confidential audit slide", cfg)
