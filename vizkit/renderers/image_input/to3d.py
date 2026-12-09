"""사용자 이미지 → 3D 모델링 파이프라인(SVG 돌출 / 깊이 부조 / TRELLIS .glb)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import cv2
import numpy as np
from PIL import Image

from vizkit.config import Settings, detect_gpu, load_settings
from vizkit.license_guard import assert_model_allowed
from vizkit.manifest import allocate_output_path
from vizkit.renderers.image_input.inspect import inspect_image
from vizkit.renderers.image_input.vectorize import vectorize_image


def generate_depth_map(
    image_path: Path,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[Path, str]:
    """Depth Anything V2 Small(Apache-2.0) 또는 CPU 에지-휘도 폴백으로 16-bit/8-bit 깊이맵 PNG를 생성한다."""
    cfg = settings or load_settings()
    assert_model_allowed(cfg.ai_image.depth_model)

    out_path = allocate_output_path(f"depth_{image_path.stem}", "png", output_dir=output_dir, settings=cfg)

    # 1순위: 로컬 캐시된 Depth-Anything-V2-Small (Apache-2.0)
    try:
        from transformers import pipeline as hf_pipeline  # type: ignore[import-not-found]

        local_dir = cfg.ai_image.local_model_dir
        if local_dir and (Path(local_dir) / "Depth-Anything-V2-Small-hf").exists():
            depth_pipe = hf_pipeline(
                task="depth-estimation",
                model=str(Path(local_dir) / "Depth-Anything-V2-Small-hf"),
            )
            with Image.open(image_path) as im:
                depth_img = depth_pipe(im.convert("RGB"))["depth"]
            depth_img.save(out_path)
            return out_path, "depth-anything-v2-small"
    except Exception:
        pass

    # 2순위: CPU 오프라인 폴백(스무딩 휘도 + 대비 정규화 기반 2.5D 부조 맵)
    img = cv2.imdecode(np.fromfile(str(image_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"이미지를 읽을 수 없습니다: {image_path}")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (15, 15), 0)
    # 배경이 밝은 경우 반전해 전경이 돌출되도록 보정
    border_mean = float(np.mean([gray[0, :].mean(), gray[-1, :].mean(), gray[:, 0].mean(), gray[:, -1].mean()]))
    if border_mean > 180:
        blurred = 255 - blurred
    norm = cv2.normalize(blurred, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    ok, encoded = cv2.imencode(".png", norm)
    if not ok:
        raise RuntimeError("깊이맵 PNG 저장에 실패했습니다.")
    encoded.tofile(str(out_path))
    return out_path, "cpu-relief-depth-fallback"


def prepare_to3d(
    image_path: Path,
    mode: Literal["auto", "svg_extrude", "depth_relief", "trellis", "screen_mockup"] = "auto",
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """사용자 이미지를 분석해 3D 모델링용 중간 자산(SVG / 깊이맵 / .glb)과 Blender 템플릿 파라미터를 준비한다."""
    cfg = settings or load_settings()
    info = inspect_image(image_path, settings=cfg)
    gpu = detect_gpu()

    chosen_mode = mode
    if chosen_mode == "auto":
        est = info["estimated_type"]
        if est == "logo_or_icon":
            chosen_mode = "svg_extrude"
        elif est == "single_object_photo" and gpu["available"] and gpu["vram_mb"] >= 16000:
            chosen_mode = "trellis"
        elif est in {"screenshot_or_table", "screenshot_or_slide"}:
            chosen_mode = "screen_mockup"
        else:
            chosen_mode = "depth_relief"

    if chosen_mode == "svg_extrude":
        svg_path = (
            image_path
            if image_path.suffix.lower() == ".svg"
            else vectorize_image(image_path, output_dir=output_dir, settings=cfg)
        )
        return {
            "mode": "svg_extrude",
            "blender_template": "svg_extrude",
            "intermediate_files": [str(svg_path)],
            "blender_params": {"svg_path": str(svg_path.resolve()), "extrude_depth": 0.12},
            "suitability": info["to3d_suitability"],
        }

    if chosen_mode == "depth_relief":
        depth_path, depth_engine = generate_depth_map(image_path, output_dir=output_dir, settings=cfg)
        return {
            "mode": "depth_relief",
            "depth_engine": depth_engine,
            "blender_template": "depth_relief",
            "intermediate_files": [str(depth_path)],
            "blender_params": {
                "image_path": str(image_path.resolve()),
                "depth_path": str(depth_path.resolve()),
                "strength": 0.25,
            },
            "suitability": info["to3d_suitability"],
        }

    if chosen_mode == "screen_mockup":
        return {
            "mode": "screen_mockup",
            "blender_template": "screen_mockup",
            "intermediate_files": [str(image_path.resolve())],
            "blender_params": {"image_path": str(image_path.resolve())},
            "suitability": info["to3d_suitability"],
        }

    if chosen_mode == "trellis":
        assert_model_allowed(cfg.ai_image.to3d_model)
        if not gpu["available"] or gpu["vram_mb"] < 16000:
            raise RuntimeError(
                f"TRELLIS 이미지→3D(.glb) 변환은 최소 16GB+ VRAM GPU가 필요합니다 "
                f"(현재: {gpu['name'] or '없음'}, {gpu['vram_mb']}MB). "
                "대안으로 `--mode depth_relief` 또는 `--mode svg_extrude`를 사용해 주세요."
            )
        raise RuntimeError(
            "TRELLIS 추론 패키지(trellis)가 설치되어 있지 않습니다. "
            "Microsoft TRELLIS(MIT) 환경을 구성하거나 `--mode depth_relief`를 사용해 주세요."
        )

    raise ValueError(f"지원하지 않는 to3d 모드입니다: {mode}")
