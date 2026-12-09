"""사용자 이미지 분석(inspect): 메타정보·EXIF·민감정보 감지·유형 추정·3D 적합도 평가."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from vizkit.config import Settings, load_settings

# 한국 컴플라이언스 민감정보 기본 정규식 패턴
BUILTIN_SENSITIVE_PATTERNS: dict[str, re.Pattern[str]] = {
    "rrn_kr": re.compile(r"\b\d{6}[- ]?[1-4]\d{6}\b"),
    "phone_kr": re.compile(r"\b01[016789][- .]?\d{3,4}[- .]?\d{4}\b"),
    "tel_kr": re.compile(r"\b0\d{1,2}[- .]\d{3,4}[- .]\d{4}\b"),
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "card_number": re.compile(r"\b(?:\d{4}[- ]?){3}\d{4}\b"),
    "ipv4": re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
}


def _detect_faces_count(image_path: Path) -> int:
    """OpenCV 기본 Haar Cascade로 이미지 내 얼굴 수를 추정한다."""
    try:
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        if not Path(cascade_path).exists():
            return 0
        img = cv2.imdecode(np.fromfile(str(image_path), dtype=np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return 0
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        detector = cv2.CascadeClassifier(cascade_path)
        faces = detector.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(36, 36))
        return int(len(faces))
    except Exception:
        return 0


def _estimate_image_type(im: Image.Image, ocr_text: str) -> tuple[str, float]:
    """색상 복잡도·알파 채널·해상도·OCR 길이를 종합해 이미지 유형과 3D 적합도를 추정한다."""
    w, h = im.size
    has_alpha = im.mode in {"RGBA", "LA"} or ("transparency" in im.info)
    arr = np.asarray(im.convert("RGB"))
    # 경계 배경의 단색 여부 확인
    border = np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]], axis=0)
    border_std = float(border.std())

    # 에지 밀도 & 고유 색상 근사
    small = cv2.resize(arr, (160, 160))
    quantized = (small // 32) * 32
    unique_colors = int(len(np.unique(quantized.reshape(-1, 3), axis=0)))
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(gray, 80, 160)
    # 수평·수직 직선 비율(표/스크린샷 추정)
    horiz = cv2.morphologyEx(edges, cv2.MORPH_OPEN, np.ones((1, 15), np.uint8))
    vert = cv2.morphologyEx(edges, cv2.MORPH_OPEN, np.ones((15, 1), np.uint8))
    grid_ratio = float((horiz.sum() + vert.sum()) / max(edges.sum(), 1))

    if has_alpha or (unique_colors <= 28 and border_std < 18):
        return "logo_or_icon", 0.92
    if grid_ratio > 0.35 or len(ocr_text) > 120:
        return "screenshot_or_table", 0.30
    if border_std < 15 and unique_colors > 28:
        return "single_object_photo", 0.85
    if w >= 1200 and h >= 650 and abs((w / max(h, 1)) - 16 / 9) < 0.25:
        return "screenshot_or_slide", 0.35
    return "photo", 0.55


def _optional_ocr(image_path: Path) -> list[dict[str, Any]]:
    """PaddleOCR이 설치된 경우 텍스트와 바운딩박스를 추출한다."""
    try:
        from paddleocr import PaddleOCR  # type: ignore[import-not-found]

        ocr = PaddleOCR(use_angle_cls=True, lang="korean", show_log=False)
        res = ocr.ocr(str(image_path), cls=True)
        items: list[dict[str, Any]] = []
        for page in res or []:
            for line in page or []:
                if not line or len(line) < 2:
                    continue
                pts, (txt, conf) = line[0], line[1]
                xs = [int(p[0]) for p in pts]
                ys = [int(p[1]) for p in pts]
                items.append(
                    {
                        "text": str(txt),
                        "confidence": round(float(conf), 3),
                        "bbox": [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)],
                    }
                )
        return items
    except Exception:
        return []


def inspect_image(image_path: Path, settings: Settings | None = None) -> dict[str, Any]:
    """사용자 제공 이미지를 로컬에서 정밀 분석해 텍스트 기반 메타 JSON을 반환한다."""
    cfg = settings or load_settings()
    if not image_path.exists():
        raise FileNotFoundError(f"이미지 파일을 찾을 수 없습니다: {image_path}")

    if image_path.suffix.lower() == ".svg":
        return {
            "path": str(image_path.resolve()),
            "format": "SVG",
            "estimated_type": "logo_or_icon",
            "has_exif": False,
            "sensitive_findings": [],
            "face_count": 0,
            "to3d_suitability": 0.95,
            "recommended_actions": ["to3d (svg_extrude)", "clean"],
            "rights_notice": "처리 전 이 이미지의 사내 사용 권한이 있는지 확인해 주세요.",
        }

    with Image.open(image_path) as im:
        width, height = im.size
        img_format = im.format or image_path.suffix.lstrip(".").upper()
        mode = im.mode
        has_alpha = mode in {"RGBA", "LA"} or ("transparency" in im.info)
        exif = im.getexif()
        has_exif = bool(exif and len(exif) > 0)

        ocr_items = _optional_ocr(image_path)
        ocr_text = "\n".join(item["text"] for item in ocr_items)
        est_type, suitability_3d = _estimate_image_type(im, ocr_text)

    face_count = _detect_faces_count(image_path)

    # 민감정보 패턴 검출
    sensitive_findings: list[dict[str, str]] = []
    all_patterns = dict(BUILTIN_SENSITIVE_PATTERNS)
    for k, pat in cfg.redaction.custom_patterns.items():
        all_patterns[k] = re.compile(pat)

    for label, pattern in all_patterns.items():
        for m in pattern.finditer(ocr_text):
            sensitive_findings.append({"type": label, "sample": m.group(0)[:4] + "***"})

    # 유형별 추천 작업 메뉴
    recommendations: list[str] = []
    if sensitive_findings or face_count > 0:
        recommendations.append("redact (민감정보/얼굴 자동 마스킹 강력 권고)")
    if has_exif:
        recommendations.append("clean (EXIF·촬영 위치정보 제거)")

    if est_type == "logo_or_icon":
        recommendations.extend(["vectorize (SVG 변환)", "to3d --mode svg_extrude (입체 로고)", "extract palette (테마 색상 추출)"])
    elif est_type in {"screenshot_or_table", "screenshot_or_slide"}:
        recommendations.extend(["annotate (박스·화살표·콜아웃)", "mockup (노트북/모니터 프레임)", "extract table (표 데이터 재렌더)"])
    elif est_type == "single_object_photo":
        recommendations.extend(["clean --remove-bg (누끼)", "to3d --mode trellis (3D 모델링)", "to3d --mode depth_relief (2.5D 부조)"])
    else:
        recommendations.extend(["clean (크롭·정리)", "to3d --mode depth_relief (2.5D 부조)", "extract palette (색상 추출)"])

    return {
        "path": str(image_path.resolve()),
        "format": img_format,
        "mode": mode,
        "width": width,
        "height": height,
        "aspect_ratio": round(width / max(height, 1), 3),
        "has_alpha": has_alpha,
        "has_exif": has_exif,
        "face_count": face_count,
        "ocr_line_count": len(ocr_items),
        "ocr_preview": ocr_text[:400],
        "sensitive_findings": sensitive_findings,
        "redact_recommended": bool(sensitive_findings or face_count > 0),
        "estimated_type": est_type,
        "to3d_suitability": suitability_3d,
        "recommended_actions": recommendations,
        "rights_notice": "처리 전 이 이미지의 사내 사용 권한이 있는지 확인해 주세요. 사용자 이미지는 외부로 전송되지 않습니다.",
    }
