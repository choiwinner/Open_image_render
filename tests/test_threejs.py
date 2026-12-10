"""Three.js 경량 3D 렌더러, 텍스트→3D 자동 매퍼, 인터랙티브 HTML, 텍스트 분리 PPTX, Blender 폴백 테스트."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pptx import Presentation

from vizkit.config import PROJECT_ROOT
from vizkit.pptx_builder import build_single_three_pptx
from vizkit.renderers.blender_runner import render_blender_headless
from vizkit.renderers.three_text_mapper import (
    build_three_spec_from_text,
    infer_icon_from_text,
    resolve_three_spec,
)
from vizkit.renderers.threejs import list_three_templates, render_three
from vizkit.schemas.specs import BlenderSpec, ThreeSpec

THREE_EXAMPLES_DIR = PROJECT_ROOT / ".opencode" / "skills" / "report-3d-three" / "references" / "examples"


def _assert_valid_png(path: Path, min_w: int = 300, min_h: int = 200) -> None:
    assert path.exists(), f"PNG 파일이 생성되지 않음: {path}"
    with Image.open(path) as im:
        assert im.width >= min_w and im.height >= min_h
        arr = np.asarray(im.convert("RGB"))
        assert float(arr.std()) > 3.0, "렌더링된 3D 이미지가 단색(빈 화면)입니다."


def _extract_slide_texts(slide) -> list[str]:
    texts: list[str] = []
    for shp in slide.shapes:
        if shp.has_text_frame and shp.text_frame.text.strip():
            texts.append(shp.text_frame.text.strip())
    return texts


def test_text_mapper_auto_templates() -> None:
    """자연어 텍스트 유형에 따라 3D 템플릿·항목·아이콘이 정확히 추론되어야 한다."""
    assert infer_icon_from_text("개인정보 암호화 접근통제") == "lock"
    assert infer_icon_from_text("클라우드 서버 인프라") in {"cloud", "server"}
    assert infer_icon_from_text("법령 규제 준수") == "scale"

    # 1. 수치 기반 KPI 막대
    s_kpi = build_three_spec_from_text("월별 이행률: 9월 84%, 10월 88%, 11월 92%, 12월 96% (목표 90%)")
    assert s_kpi.template == "kpi_bars_3d"
    assert len(s_kpi.bars) == 4
    assert s_kpi.unit == "%"
    assert s_kpi.target_line == 90.0

    # 2. 계층 아키텍처
    s_arch = build_three_spec_from_text(
        "컴플라이언스 3선 방어 체계: 1선 현업(자율 점검), 2선 컴플라이언스(모니터링), 3선 내부감사(독립 검증)"
    )
    assert s_arch.template == "layered_arch"
    assert len(s_arch.layers) == 3

    # 3. 단계/화살표 흐름
    s_flow = build_three_spec_from_text("개인정보 처리 절차: 수집 암호화 → 접근 통제 → 상시 감사 → 안전 파기")
    assert s_flow.template == "flow_3d"
    assert len(s_flow.nodes) == 4

    # 4. 컨셉 일러스트
    s_concept = build_three_spec_from_text("금융 클라우드 보안, 데이터 암호화, 실시간 이상탐지, 자동 감사 보고")
    assert s_concept.template == "concept_scene"
    assert s_concept.focal_icon is not None
    assert len(s_concept.nodes) >= 3

    # 5. 단일 아이콘 요청
    s_icon = build_three_spec_from_text("정보보호 방패 아이콘")
    assert s_icon.template == "iso_icon"
    assert s_icon.focal_icon == "shield"


def test_three_list_templates() -> None:
    templates = list_three_templates()
    names = {t["name"] for t in templates}
    assert {"layered_arch", "kpi_bars_3d", "iso_icon", "svg_extrude", "screen_mockup", "flow_3d", "concept_scene"} <= names


def test_three_render_layered_arch_editable_and_html(tmp_path: Path) -> None:
    """3D 계층 아키텍처의 PNG + 인터랙티브 HTML + 텍스트 분리형 편집 가능 PPTX를 검증한다."""
    raw = json.loads((THREE_EXAMPLES_DIR / "layered_arch.json").read_text(encoding="utf-8"))
    spec = ThreeSpec.model_validate({**raw, "export_html": True, "editable_pptx": True})
    res = render_three(spec, output_dir=tmp_path, capture_full_png=True, capture_clean=True)

    assert res.png_path is not None
    assert res.clean_png_path is not None
    assert res.html_path is not None
    _assert_valid_png(res.png_path)
    _assert_valid_png(res.clean_png_path)

    # 오프라인 인터랙티브 HTML 검증
    html_txt = res.html_path.read_text(encoding="utf-8")
    assert "OrbitControls" in html_txt
    assert "window.THREE" in html_txt
    assert len(res.anchors) == 3

    # 텍스트 분리형 PPTX 검증: 3D 배경 PNG 1장 + 편집 가능한 계층 텍스트가 네이티브 도형으로 들어가야 함
    pptx_path = build_single_three_pptx(res.spec, render_result=res, output_dir=tmp_path)
    assert pptx_path.exists()
    prs = Presentation(str(pptx_path))
    assert len(prs.slides) == 2
    body_texts = " ".join(_extract_slide_texts(prs.slides[1]))
    assert "내부감사" in body_texts
    assert "컴플라이언스" in body_texts
    assert "현업 운영" in body_texts


def test_three_render_kpi_bars_and_from_text_flow(tmp_path: Path) -> None:
    """3D KPI 막대(목표 평면 포함)와 자연어 텍스트→3D 흐름도 렌더링 및 PPTX 텍스트 분리를 검증한다."""
    raw_kpi = json.loads((THREE_EXAMPLES_DIR / "kpi_bars_3d.json").read_text(encoding="utf-8"))
    res_kpi = render_three(
        ThreeSpec.model_validate({**raw_kpi, "editable_pptx": True}),
        output_dir=tmp_path,
        capture_full_png=True,
        capture_clean=True,
    )
    assert res_kpi.png_path is not None and res_kpi.clean_png_path is not None
    _assert_valid_png(res_kpi.png_path)
    pptx_kpi = build_single_three_pptx(res_kpi.spec, render_result=res_kpi, output_dir=tmp_path)
    prs_kpi = Presentation(str(pptx_kpi))
    kpi_texts = " ".join(_extract_slide_texts(prs_kpi.slides[1]))
    assert "95.2%" in kpi_texts
    assert "12월" in kpi_texts
    assert "목표" in kpi_texts

    # 자연어 텍스트 → 3D 흐름도
    flow_spec = build_three_spec_from_text(
        "개인정보 보호 절차: 수집 암호화 → 접근 통제 → 상시 감사",
        editable_pptx=True,
    )
    res_flow = render_three(flow_spec, output_dir=tmp_path, capture_full_png=True, capture_clean=True)
    assert res_flow.png_path is not None
    _assert_valid_png(res_flow.png_path)
    pptx_flow = build_single_three_pptx(res_flow.spec, render_result=res_flow, output_dir=tmp_path)
    prs_flow = Presentation(str(pptx_flow))
    flow_texts = " ".join(_extract_slide_texts(prs_flow.slides[1]))
    assert "수집 암호화" in flow_texts
    assert "상시 감사" in flow_texts


def test_three_svg_extrude_and_screen_mockup(tmp_path: Path) -> None:
    """SVG 로고 3D 돌출 및 3D 노트북 화면 목업 렌더링을 검증한다."""
    svg_file = tmp_path / "logo.svg"
    svg_file.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">'
        '<rect x="15" y="15" width="90" height="90" rx="16" fill="#1F3A5F"/>'
        '<circle cx="60" cy="60" r="26" fill="#2E86AB"/>'
        "</svg>",
        encoding="utf-8",
    )
    res_svg = render_three(
        resolve_three_spec(ThreeSpec(title="로고돌출", template="svg_extrude", svg_path=str(svg_file))),
        output_dir=tmp_path,
    )
    assert res_svg.png_path is not None
    _assert_valid_png(res_svg.png_path)

    shot = tmp_path / "dashboard.png"
    im = Image.new("RGB", (960, 540), (240, 245, 252))
    draw = ImageDraw.Draw(im)
    draw.rectangle([0, 0, 960, 80], fill=(31, 58, 95))
    draw.rectangle([60, 120, 420, 440], fill=(46, 134, 171))
    draw.rectangle([480, 120, 900, 440], fill=(59, 165, 92))
    im.save(shot)

    res_mock = render_three(
        ThreeSpec(title="대시보드3D목업", template="screen_mockup", image_path=str(shot), device="laptop"),
        output_dir=tmp_path,
    )
    assert res_mock.png_path is not None
    _assert_valid_png(res_mock.png_path)


def test_blender_fallback_to_three_when_missing(tmp_path: Path, monkeypatch) -> None:
    """Blender가 미설치된 환경에서도 호환 템플릿은 Three.js로 자동 폴백되어야 한다."""
    monkeypatch.setattr("vizkit.renderers.blender_runner.find_blender_executable", lambda _cfg=None: None)
    b_spec = BlenderSpec(
        template="iso_icon",
        title="폴백방패",
        params={"icon": "shield", "primary_color": "#1F3A5F", "accent_color": "#2E86AB"},
        width=640,
        height=640,
    )
    out_png, meta = render_blender_headless(b_spec, output_dir=tmp_path, fallback_to_three=True)
    _assert_valid_png(out_png)
    assert meta.get("fallback_engine") == "threejs-webgl"
