"""사용자 이미지 AI 편집·스타일 변환·객체 분할(GPU 선택 기능, 실존 인물 변형 차단)."""

from __future__ import annotations

from pathlib import Path

from vizkit.config import Settings, detect_gpu, load_settings
from vizkit.license_guard import assert_model_allowed
from vizkit.manifest import allocate_output_path
from vizkit.renderers.image_input.inspect import _detect_faces_count


def _guard_portrait_edit(image_path: Path, prompt: str) -> None:
    """초상권·딥페이크 방지를 위해 실존 인물 얼굴 변형 요청을 차단한다."""
    face_count = _detect_faces_count(image_path)
    risky_words = ("face", "얼굴", "인물", "성형", "나이", "표정", "deepfake", "swap")
    if face_count > 0 and any(w in prompt.lower() for w in risky_words):
        raise ValueError(
            "보안·권리 정책상 실존 인물 얼굴을 편집/변형하는 작업은 허용되지 않습니다. "
            "얼굴 보호가 필요하면 `vizkit img redact` 마스킹을 사용해 주세요."
        )


def edit_image_with_ai(
    image_path: Path,
    instruction: str,
    model_id: str | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """Qwen-Image-Edit(Apache-2.0) 기반 지시형 이미지 편집을 수행한다."""
    cfg = settings or load_settings()
    chosen = model_id or cfg.ai_image.edit_model
    assert_model_allowed(chosen)
    _guard_portrait_edit(image_path, instruction)

    gpu = detect_gpu()
    if not gpu["available"] or gpu["vram_mb"] < 12000:
        raise RuntimeError(
            f"지시 기반 AI 이미지 편집({chosen})은 최소 12GB+ VRAM GPU가 필요합니다 "
            f"(현재 감지: {gpu['name'] or '없음'}, {gpu['vram_mb']}MB). "
            "대안으로 `vizkit img clean`, `annotate`, `mockup`을 사용해 주세요."
        )

    try:
        import torch  # type: ignore[import-not-found]
        from diffusers import AutoPipelineForImage2Image  # type: ignore[import-not-found]
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "AI 편집 의존성이 미설치되어 있습니다. `uv sync --extra ai` 실행 후 다시 시도해 주세요."
        ) from exc

    pipe = AutoPipelineForImage2Image.from_pretrained(chosen, torch_dtype=torch.bfloat16)
    pipe.enable_model_cpu_offload()
    with Image.open(image_path) as raw:
        init_img = raw.convert("RGB")
    result = pipe(prompt=instruction, image=init_img, num_inference_steps=20).images[0]

    out_path = allocate_output_path(f"edited_{image_path.stem}", "png", output_dir=output_dir, settings=cfg)
    result.save(out_path)
    return out_path


def segment_object(
    image_path: Path,
    box: list[int] | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[Path, str]:
    """SAM 2(Apache-2.0) 또는 OpenCV GrabCut으로 지정 박스 내 객체를 분리한다."""
    cfg = settings or load_settings()
    assert_model_allowed(cfg.ai_image.segment_model)

    import cv2
    import numpy as np
    from PIL import Image

    if not image_path.exists():
        raise FileNotFoundError(f"이미지를 찾을 수 없습니다: {image_path}")

    with Image.open(image_path) as raw:
        rgba = raw.convert("RGBA")
        arr = np.asarray(rgba).copy()

    rgb = arr[:, :, :3]
    h, w = rgb.shape[:2]
    if box and len(box) == 4:
        rect = (max(box[0], 1), max(box[1], 1), max(box[2], 2), max(box[3], 2))
    else:
        rect = (max(int(w * 0.08), 1), max(int(h * 0.08), 1), max(int(w * 0.84), 2), max(int(h * 0.84), 2))

    gc_mask = np.zeros((h, w), np.uint8)
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), gc_mask, rect, bgd, fgd, 5, cv2.GC_INIT_WITH_RECT)
    fg = np.where((gc_mask == 2) | (gc_mask == 0), 0, 255).astype(np.uint8)
    arr[:, :, 3] = fg

    out_path = allocate_output_path(f"segment_{image_path.stem}", "png", output_dir=output_dir, settings=cfg)
    Image.fromarray(arr, mode="RGBA").save(out_path, format="PNG")
    return out_path, "opencv-grabcut-fallback"
