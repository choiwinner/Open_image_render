"""산출물 자가 검수(QA): 오버플로 결과 정리, 이미지 유효성, PaddleOCR 한글 검증, 선택 VLM 검수."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import httpx
import numpy as np
from PIL import Image

from vizkit.config import Settings, load_settings
from vizkit.renderers.html_render import OverflowReport

TOFU_CHARS = ("\ufffd", "□", "▯", "▢")


def check_image_integrity(image_path: Path) -> list[str]:
    """이미지가 손상되었거나 단색(빈 화면)인지 기본 검사한다."""
    warnings: list[str] = []
    if not image_path.exists():
        return [f"출력 파일이 존재하지 않습니다: {image_path}"]
    with Image.open(image_path) as im:
        w, h = im.size
        if w < 100 or h < 60:
            warnings.append(f"이미지 해상도가 너무 작습니다({w}x{h}).")
        arr = np.asarray(im.convert("RGB"))
        if float(arr.std()) < 1.5:
            warnings.append("렌더링된 이미지가 거의 단색(빈 화면)입니다. 데이터를 확인해 주세요.")
    return warnings


def run_ocr_check(
    image_path: Path,
    expected_texts: list[str] | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """PaddleOCR(한국어)로 산출물 텍스트 깨짐(두부 문자) 및 핵심 텍스트 누락을 점검한다."""
    cfg = settings or load_settings()
    if cfg.qa.check_ocr is False:
        return {"ocr_ok": None, "skipped": True, "notes": ["설정에서 OCR 검증이 비활성화됨"]}

    try:
        from paddleocr import PaddleOCR  # type: ignore[import-not-found]
    except ImportError:
        return {
            "ocr_ok": None,
            "skipped": True,
            "notes": ["PaddleOCR 미설치(`uv sync --extra ocr`로 활성화 가능)"],
        }

    notes: list[str] = []
    try:
        ocr = PaddleOCR(use_angle_cls=True, lang="korean", show_log=False)
        result = ocr.ocr(str(image_path), cls=True)
        extracted: list[str] = []
        for page in result or []:
            for line in page or []:
                if line and len(line) >= 2 and line[1]:
                    extracted.append(str(line[1][0]))
        joined = " ".join(extracted)

        tofu_found = [ch for ch in TOFU_CHARS if ch in joined]
        if tofu_found:
            notes.append(f"한글 깨짐(두부 문자)이 탐지되었습니다: {tofu_found}")

        missing: list[str] = []
        for expected in expected_texts or []:
            token = expected.strip()
            if token and token[:6] not in joined:
                missing.append(token)
        if missing:
            notes.append(f"일부 기대 텍스트가 OCR에서 확인되지 않았습니다: {missing[:5]}")

        return {
            "ocr_ok": len(tofu_found) == 0 and len(missing) == 0,
            "skipped": False,
            "extracted_count": len(extracted),
            "notes": notes,
        }
    except Exception as exc:
        return {"ocr_ok": None, "skipped": True, "notes": [f"OCR 실행 중 예외: {exc}"]}


def run_vlm_check(image_path: Path, settings: Settings | None = None) -> dict[str, Any]:
    """사내 OpenAI 호환 VLM 엔드포인트가 설정된 경우 가독성·겹침·잘림 체크리스트를 질의한다."""
    cfg = settings or load_settings()
    if not cfg.qa.vlm_endpoint or not cfg.qa.vlm_model:
        return {"vlm_ok": None, "skipped": True, "notes": []}

    img_b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    payload = {
        "model": cfg.qa.vlm_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "이 보고서 이미지를 검수해 주세요. "
                            "1) 글자 겹침 2) 텍스트 잘림 3) 한글 깨짐 4) 가독성 문제가 있으면 "
                            "한국어로 짧게 지적하고, 문제가 없으면 '이상 없음'이라고 답하세요."
                        ),
                    },
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}},
                ],
            }
        ],
        "max_tokens": 250,
    }
    headers = {"Content-Type": "application/json"}
    if cfg.qa.vlm_api_key:
        headers["Authorization"] = f"Bearer {cfg.qa.vlm_api_key}"

    try:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(cfg.qa.vlm_endpoint, json=payload, headers=headers)
            resp.raise_for_status()
            reply = resp.json()["choices"][0]["message"]["content"]
            ok = "이상 없음" in reply
            return {"vlm_ok": ok, "skipped": False, "notes": [reply.strip()]}
    except Exception as exc:
        return {"vlm_ok": None, "skipped": True, "notes": [f"VLM 검수 호출 실패: {exc}"]}


def run_qa_pipeline(
    image_path: Path,
    overflow_report: OverflowReport | None = None,
    expected_texts: list[str] | None = None,
    settings: Settings | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """오버플로, 이미지 무결성, OCR, (선택)VLM 검수를 통합 실행하고 (qa_dict, warnings)를 반환한다."""
    cfg = settings or load_settings()
    warnings: list[str] = []
    notes: list[str] = []

    integrity_warns = check_image_integrity(image_path)
    warnings.extend(integrity_warns)
    notes.extend(integrity_warns)

    overflow_ok: bool | None = True
    if overflow_report is not None:
        if overflow_report.overflow_detected and overflow_report.resolved:
            msg = (
                f"텍스트 오버플로를 탐지해 폰트 배율을 {overflow_report.final_scale:.2f}배로 "
                f"자동 축소({overflow_report.attempts}회 시도)하여 해결했습니다."
            )
            notes.append(msg)
        elif overflow_report.overflow_detected and not overflow_report.resolved:
            overflow_ok = False
            msg = (
                f"폰트 축소({overflow_report.final_scale:.2f}배) 후에도 일부 요소에 오버플로가 "
                f"남아 있습니다: {', '.join(overflow_report.elements[:3])}"
            )
            warnings.append(msg)
            notes.append(msg)

    ocr_res = run_ocr_check(image_path, expected_texts=expected_texts, settings=cfg)
    if ocr_res.get("ocr_ok") is False:
        warnings.extend(ocr_res.get("notes", []))
    notes.extend(ocr_res.get("notes", []))

    vlm_res = run_vlm_check(image_path, settings=cfg)
    if vlm_res.get("vlm_ok") is False:
        warnings.extend(vlm_res.get("notes", []))
    notes.extend(vlm_res.get("notes", []))

    qa_dict = {
        "overflow_ok": overflow_ok,
        "ocr_ok": ocr_res.get("ocr_ok"),
        "vlm_ok": vlm_res.get("vlm_ok"),
        "notes": notes,
    }
    return qa_dict, warnings
