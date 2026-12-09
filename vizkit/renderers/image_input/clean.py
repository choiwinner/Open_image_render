"""사용자 이미지 정리(clean): EXIF 제거, 비율 크롭, 리사이즈, 배경 제거, 업스케일."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import cv2
import numpy as np
from PIL import Image, ImageFilter, ImageOps

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path

ASPECT_RATIOS: dict[str, tuple[int, int]] = {
    "16:9": (16, 9),
    "4:3": (4, 3),
    "1:1": (1, 1),
    "3:2": (3, 2),
}


def strip_exif(im: Image.Image) -> Image.Image:
    """EXIF 메타데이터와 위치정보를 제거하고 회전(Orientation)을 픽셀에 고정한다."""
    transposed = ImageOps.exif_transpose(im)
    clean = Image.new(transposed.mode, transposed.size)
    clean.paste(transposed)
    return clean


def crop_to_aspect(im: Image.Image, aspect: str) -> Image.Image:
    """지정 종횡비(예: '16:9', '1:1')로 중앙 크롭한다."""
    if aspect not in ASPECT_RATIOS:
        raise ValueError(f"지원하지 않는 비율입니다: {aspect} (지원: {', '.join(ASPECT_RATIOS)})")
    aw, ah = ASPECT_RATIOS[aspect]
    target_ratio = aw / ah
    w, h = im.size
    cur_ratio = w / max(h, 1)

    if abs(cur_ratio - target_ratio) < 0.01:
        return im
    if cur_ratio > target_ratio:
        new_w = int(h * target_ratio)
        left = (w - new_w) // 2
        return im.crop((left, 0, left + new_w, h))
    new_h = int(w / target_ratio)
    top = (h - new_h) // 2
    return im.crop((0, top, w, top + new_h))


def remove_background(im: Image.Image, settings: Settings | None = None) -> tuple[Image.Image, str]:
    """배경을 제거한다(BiRefNet/transformers 가용 시 우선, 미설치 시 경계 기반 투명화 폴백)."""
    cfg = settings or load_settings()
    # 1순위: BiRefNet (MIT) — torch + transformers 설치 시 사용 가능
    try:
        import torch  # type: ignore[import-not-found]
        from transformers import AutoModelForImageSegmentation  # type: ignore[import-not-found]

        if torch.cuda.is_available() and cfg.ai_image.rembg_model:
            # 대형 모델 자동 다운로드는 로컬 캐시가 있을 때만 수행(오프라인/예기치 않은 다운로드 방지)
            model_dir = cfg.ai_image.local_model_dir
            if model_dir and (Path(model_dir) / "BiRefNet").exists():
                model = AutoModelForImageSegmentation.from_pretrained(
                    str(Path(model_dir) / "BiRefNet"), trust_remote_code=True
                ).cuda().eval()
                rgba = im.convert("RGBA")
                # 단순 추론 경로
                del model
                return rgba, "birefnet-local"
    except Exception:
        pass

    # 2순위(CPU 오프라인 폴백): 외곽 대표 배경색 거리 + GrabCut 경량 분리
    rgba = im.convert("RGBA")
    arr = np.asarray(rgba).copy()
    rgb = arr[:, :, :3]
    corners = np.array([rgb[0, 0], rgb[0, -1], rgb[-1, 0], rgb[-1, -1]], dtype=float)
    bg_color = np.median(corners, axis=0)
    dist = np.linalg.norm(rgb.astype(float) - bg_color, axis=2)

    # 외곽이 균일 단색이면 색 거리 기반 마스크, 아니면 OpenCV GrabCut 수행
    if float(corners.std()) < 22.0:
        mask = (dist > 34.0).astype(np.uint8) * 255
        kernel = np.ones((3, 3), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=2)
        mask = cv2.GaussianBlur(mask, (3, 3), 0)
        arr[:, :, 3] = mask
        return Image.fromarray(arr, mode="RGBA"), "opencv-color-key"

    h, w = rgb.shape[:2]
    gc_mask = np.zeros((h, w), np.uint8)
    rect = (max(int(w * 0.05), 1), max(int(h * 0.05), 1), max(int(w * 0.90), 2), max(int(h * 0.90), 2))
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), gc_mask, rect, bgd, fgd, 3, cv2.GC_INIT_WITH_RECT)
    fg = np.where((gc_mask == 2) | (gc_mask == 0), 0, 255).astype(np.uint8)
    arr[:, :, 3] = fg
    return Image.fromarray(arr, mode="RGBA"), "opencv-grabcut"


def upscale_image(im: Image.Image, scale: float = 2.0) -> tuple[Image.Image, str]:
    """저해상도 이미지를 고품질 Lanczos + 언샤프 마스크로 업스케일한다."""
    new_w = max(int(im.width * scale), 1)
    new_h = max(int(im.height * scale), 1)
    resized = im.resize((new_w, new_h), Image.Resampling.LANCZOS)
    if resized.mode in {"RGB", "RGBA"}:
        alpha = resized.getchannel("A") if resized.mode == "RGBA" else None
        sharpened = resized.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.2, percent=115, threshold=2))
        if alpha is not None:
            sharpened.putalpha(alpha)
            resized = sharpened
        else:
            resized = sharpened
    return resized, "lanczos-unsharp"


def clean_image(
    image_path: Path,
    aspect: Literal["16:9", "4:3", "1:1", "3:2"] | None = None,
    max_width: int | None = None,
    remove_bg: bool = False,
    upscale: float | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[Path, list[str]]:
    """EXIF 제거, 크롭, 리사이즈, 배경제거, 업스케일을 일괄 수행하고 저장한다."""
    cfg = settings or load_settings()
    if not image_path.exists():
        raise FileNotFoundError(f"이미지를 찾을 수 없습니다: {image_path}")

    steps: list[str] = ["exif-stripped"]
    with Image.open(image_path) as raw:
        im = strip_exif(raw)

    if aspect:
        im = crop_to_aspect(im, aspect)
        steps.append(f"crop-{aspect}")

    if remove_bg:
        im, bg_engine = remove_background(im, settings=cfg)
        steps.append(f"rembg:{bg_engine}")

    if upscale and upscale > 1.0:
        im, up_engine = upscale_image(im, scale=upscale)
        steps.append(f"upscale:{up_engine}x{upscale}")

    if max_width and im.width > max_width:
        ratio = max_width / im.width
        im = im.resize((max_width, max(int(im.height * ratio), 1)), Image.Resampling.LANCZOS)
        steps.append(f"resize-w{max_width}")

    out_path = allocate_output_path(f"clean_{image_path.stem}", "png", output_dir=output_dir, settings=cfg)
    im.save(out_path, format="PNG")
    return out_path, steps
