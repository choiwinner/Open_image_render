"""사용자 이미지 민감정보 마스킹(redact): 개인정보 정규식 + 얼굴 검출 + 수동 영역 블러/박스."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

import cv2
import numpy as np

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.renderers.image_input.inspect import BUILTIN_SENSITIVE_PATTERNS, _optional_ocr


def detect_sensitive_regions(
    image_path: Path,
    blur_faces: bool = True,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """OCR 텍스트 정규식 및 얼굴 검출로 마스킹 대상 바운딩박스 목록을 탐지한다."""
    cfg = settings or load_settings()
    regions: list[dict[str, Any]] = []

    # 1. 텍스트 기반 민감정보(OCR 설치 시)
    patterns = dict(BUILTIN_SENSITIVE_PATTERNS)
    for k, pat in cfg.redaction.custom_patterns.items():
        patterns[k] = re.compile(pat)

    for item in _optional_ocr(image_path):
        txt = item["text"]
        for label, pat in patterns.items():
            if pat.search(txt):
                regions.append(
                    {
                        "kind": f"text:{label}",
                        "bbox": item["bbox"],
                        "preview": txt[:4] + "***",
                    }
                )
                break

    # 2. 얼굴 영역 검출 (OpenCV)
    if blur_faces:
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        if Path(cascade_path).exists():
            img = cv2.imdecode(np.fromfile(str(image_path), dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is not None:
                gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                detector = cv2.CascadeClassifier(cascade_path)
                faces = detector.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(36, 36))
                for (x, y, w, h) in faces:
                    regions.append(
                        {
                            "kind": "face",
                            "bbox": [int(x), int(y), int(w), int(h)],
                            "preview": "얼굴 영역",
                        }
                    )
    return regions


def redact_image(
    image_path: Path,
    manual_boxes: list[list[int]] | None = None,
    auto_detect: bool = True,
    blur_faces: bool | None = None,
    style: Literal["blur", "box"] | None = None,
    dry_run: bool = False,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[Path | None, list[dict[str, Any]]]:
    """탐지된 민감정보 및 수동 지정 영역을 블러 또는 검은 박스로 마스킹한다."""
    cfg = settings or load_settings()
    if not image_path.exists():
        raise FileNotFoundError(f"이미지를 찾을 수 없습니다: {image_path}")

    use_faces = cfg.redaction.blur_faces if blur_faces is None else blur_faces
    use_style = style or cfg.redaction.default_style

    regions: list[dict[str, Any]] = []
    if auto_detect:
        regions.extend(detect_sensitive_regions(image_path, blur_faces=use_faces, settings=cfg))
    for idx, box in enumerate(manual_boxes or [], start=1):
        if len(box) == 4:
            regions.append({"kind": "manual", "bbox": [int(v) for v in box], "preview": f"수동영역#{idx}"})

    if dry_run:
        return None, regions

    img = cv2.imdecode(np.fromfile(str(image_path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"이미지를 읽을 수 없습니다: {image_path}")

    img_h, img_w = img.shape[:2]
    for reg in regions:
        x, y, w, h = reg["bbox"]
        x1 = max(0, x - 4)
        y1 = max(0, y - 4)
        x2 = min(img_w, x + w + 4)
        y2 = min(img_h, y + h + 4)
        if x2 <= x1 or y2 <= y1:
            continue
        if use_style == "box":
            cv2.rectangle(img, (x1, y1), (x2, y2), (24, 24, 24), thickness=-1)
        else:
            roi = img[y1:y2, x1:x2]
            ksize = max(15, (min(x2 - x1, y2 - y1) // 2) | 1)
            img[y1:y2, x1:x2] = cv2.GaussianBlur(roi, (ksize, ksize), 0)

    out_path = allocate_output_path(f"redacted_{image_path.stem}", "png", output_dir=output_dir, settings=cfg)
    ok, encoded = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError("마스킹 이미지 인코딩에 실패했습니다.")
    encoded.tofile(str(out_path))
    return out_path, regions
