"""상업 이용 가능 라이선스 검증 및 금지 모델 차단 가드."""

from __future__ import annotations

from dataclasses import dataclass


class BlockedModelError(ValueError):
    """상업 이용 불가 또는 지역 제한이 있는 모델/도구 사용 시 발생하는 예외."""


@dataclass(frozen=True)
class BlockedRule:
    """금지 규칙 정의."""

    pattern: str
    reason: str
    alternative: str


# 계획서 §3.2 금지 목록 (소문자 부분 일치 검사)
BLOCKED_RULES: tuple[BlockedRule, ...] = (
    BlockedRule(
        pattern="hunyuan",
        reason="Tencent 라이선스가 대한민국·EU·UK 지역을 적용 범위에서 제외하여 국내 사용 불가",
        alternative="이미지 생성은 Tongyi-MAI/Z-Image-Turbo, 3D 생성은 microsoft/TRELLIS 사용",
    ),
    BlockedRule(
        pattern="rmbg-2.0",
        reason="BRIA RMBG-2.0은 CC BY-NC 4.0(비상업) 라이선스",
        alternative="ZhengPeng7/BiRefNet (MIT) 사용",
    ),
    BlockedRule(
        pattern="briaai/rmbg",
        reason="BRIA RMBG 계열은 비상업 라이선스",
        alternative="ZhengPeng7/BiRefNet (MIT) 사용",
    ),
    BlockedRule(
        pattern="flux.1-dev",
        reason="FLUX.1 [dev]는 비상업(FLUX.1-dev Non-Commercial) 라이선스",
        alternative="black-forest-labs/FLUX.1-schnell (Apache-2.0) 또는 Z-Image-Turbo 사용",
    ),
    BlockedRule(
        pattern="flux.1-kontext-dev",
        reason="FLUX.1 Kontext [dev]는 비상업 라이선스",
        alternative="Qwen/Qwen-Image-Edit (Apache-2.0) 사용",
    ),
    BlockedRule(
        pattern="stable-diffusion-3",
        reason="Stability Community License(매출 기준 제한)로 기본 제외",
        alternative="Tongyi-MAI/Z-Image-Turbo 또는 FLUX.1-schnell (Apache-2.0) 사용",
    ),
    BlockedRule(
        pattern="stable-fast-3d",
        reason="Stability Community License(매출 기준 제한)로 기본 제외",
        alternative="microsoft/TRELLIS (MIT) 사용",
    ),
    BlockedRule(
        pattern="sv3d",
        reason="Stability Community License(매출 기준 제한)로 기본 제외",
        alternative="microsoft/TRELLIS (MIT) 사용",
    ),
    BlockedRule(
        pattern="qwen2.5-vl-3b",
        reason="Qwen2.5-VL 3B는 Apache-2.0이 아닌 별도 라이선스 적용",
        alternative="Qwen/Qwen2.5-VL-7B-Instruct (Apache-2.0) 사용",
    ),
    BlockedRule(
        pattern="qwen2.5-vl-72b",
        reason="Qwen2.5-VL 72B는 Apache-2.0이 아닌 별도 라이선스 적용",
        alternative="Qwen/Qwen2.5-VL-7B-Instruct (Apache-2.0) 사용",
    ),
    BlockedRule(
        pattern="depth-anything-v2-base",
        reason="Depth Anything V2 Base는 CC BY-NC 4.0(비상업) 라이선스",
        alternative="depth-anything/Depth-Anything-V2-Small-hf (Apache-2.0) 사용",
    ),
    BlockedRule(
        pattern="depth-anything-v2-large",
        reason="Depth Anything V2 Large는 CC BY-NC 4.0(비상업) 라이선스",
        alternative="depth-anything/Depth-Anything-V2-Small-hf (Apache-2.0) 사용",
    ),
    BlockedRule(
        pattern="depth-anything-v2-giant",
        reason="Depth Anything V2 Giant는 CC BY-NC 4.0(비상업) 라이선스",
        alternative="depth-anything/Depth-Anything-V2-Small-hf (Apache-2.0) 사용",
    ),
    BlockedRule(
        pattern="potrace",
        reason="potrace는 GPL 라이선스로 번들 제외",
        alternative="vtracer (MIT) 사용",
    ),
)

# 이미지 검색 시 허용하는 상업 이용 가능 라이선스 정규화 집합
COMMERCIAL_IMAGE_LICENSES: frozenset[str] = frozenset(
    {
        "cc0",
        "pdm",
        "public domain",
        "public-domain",
        "by",
        "cc-by",
        "cc by",
        "cc-by-4.0",
        "cc-by-3.0",
        "cc-by-2.0",
        "by-sa",
        "cc-by-sa",
        "cc by-sa",
        "cc-by-sa-4.0",
        "cc-by-sa-3.0",
        "pexels",
        "pixabay",
        "mit",
        "apache-2.0",
    }
)


def assert_model_allowed(model_id: str | None) -> None:
    """모델 ID 또는 도구명이 금지 목록에 해당하는지 검사하고 위반 시 예외를 발생시킨다."""
    if not model_id:
        return
    normalized = model_id.strip().lower().replace("_", "-")
    for rule in BLOCKED_RULES:
        if rule.pattern in normalized:
            raise BlockedModelError(
                f"사용 금지된 모델/도구입니다: '{model_id}'. "
                f"사유: {rule.reason}. 대안: {rule.alternative}"
            )


def is_commercial_image_license(license_str: str | None) -> bool:
    """이미지 라이선스 문자열이 상업 이용 허용 범위(NC/ND 제외)인지 판별한다."""
    if not license_str:
        return False
    norm = license_str.strip().lower().replace("_", "-")
    # 비상업(nc) 또는 변경금지(nd)가 포함되면 제외
    if "nc" in norm.split("-") or "noncommercial" in norm or "nd" in norm.split("-"):
        return False
    if norm in COMMERCIAL_IMAGE_LICENSES:
        return True
    for prefix in ("cc0", "cc-by", "cc by", "public domain", "pdm"):
        if norm.startswith(prefix) and "nc" not in norm and "nd" not in norm:
            return True
    return False
