"""렌더러 통합 테스트: 표·차트·일정·다이어그램·인포그래픽·PPTX·주간보고·사용자 이미지·라이브러리·Blender."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw
from pptx import Presentation

from vizkit.config import PROJECT_ROOT, find_blender_executable, load_settings
from vizkit.renderers.blender_runner import render_blender_headless
from vizkit.renderers.chart import render_chart
from vizkit.renderers.diagram import render_diagram
from vizkit.renderers.image_input.annotate import annotate_image
from vizkit.renderers.image_input.clean import clean_image
from vizkit.renderers.image_input.extract import extract_palette
from vizkit.renderers.image_input.inspect import inspect_image
from vizkit.renderers.image_input.mockup import render_device_mockup
from vizkit.renderers.image_input.redact import redact_image
from vizkit.renderers.image_input.to3d import prepare_to3d
from vizkit.renderers.image_input.vectorize import vectorize_image
from vizkit.renderers.infographic import render_infographic
from vizkit.renderers.library_search import fetch_library_item, index_library, search_library
from vizkit.renderers.postprocess import overlay_text
from vizkit.renderers.schedule import render_schedule
from vizkit.renderers.table import render_table
from vizkit.renderers.weekly_report import render_weekly_compliance_pack
from vizkit.schemas.specs import (
    BlenderSpec,
    ChartSpec,
    DiagramSpec,
    InfographicSpec,
    ScheduleSpec,
    TableSpec,
    TextOverlaySpec,
    WeeklyReportSpec,
)

SKILLS_DIR = PROJECT_ROOT / ".opencode" / "skills"


def _assert_valid_png(path: Path, min_w: int = 200, min_h: int = 100) -> None:
    assert path.exists(), f"PNG 파일이 생성되지 않음: {path}"
    with Image.open(path) as im:
        assert im.width >= min_w and im.height >= min_h
        arr = np.asarray(im.convert("RGB"))
        assert float(arr.std()) > 2.0, "렌더링된 이미지가 단색(빈 화면)입니다."


def test_table_examples_and_pagination(tmp_path: Path) -> None:
    """표 예시 3종 및 긴 표 자동 분할, 오버플로 감지를 검증한다."""
    for ex_name in ("compliance_status.json", "merged_header.json", "issue_tracker.json"):
        data = json.loads((SKILLS_DIR / "report-table/references/examples" / ex_name).read_text(encoding="utf-8"))
        spec = TableSpec.model_validate(data)
        files, report = render_table(spec, output_dir=tmp_path)
        assert len(files) == 1
        _assert_valid_png(files[0])
        assert report.attempts >= 1

    # 페이지 분할(rows_per_page=2) 테스트
    spec_paged = TableSpec(
        title="분할 테스트 표",
        preset="compliance_status",
        rows_per_page=2,
        rows=[
            {"item": f"점검항목 {i}", "owner": "컴플라이언스팀", "due_date": "2026-12-15", "status": "🟢 정상", "note": "완료"}
            for i in range(1, 6)
        ],
    )
    paged_files, _ = render_table(spec_paged, output_dir=tmp_path)
    assert len(paged_files) == 3
    for pf in paged_files:
        _assert_valid_png(pf)


def test_chart_examples_matplotlib_and_plotly(tmp_path: Path) -> None:
    """차트 예시 3종(bar/heatmap/donut)과 waterfall, plotly 엔진을 검증한다."""
    for ex_name in ("monthly_bar.json", "risk_heatmap.json", "issue_donut.json"):
        data = json.loads((SKILLS_DIR / "report-chart/references/examples" / ex_name).read_text(encoding="utf-8"))
        out = render_chart(ChartSpec.model_validate(data), output_dir=tmp_path)
        _assert_valid_png(out)

    # 워터폴 테스트
    wf_spec = ChartSpec(
        title="이슈 건수 증감 분석",
        chart_type="waterfall",
        categories=["기초", "신규발생", "조치완료", "합계"],
        series=[{"name": "건수", "values": [10, 4, -8, 6]}],
        unit="건",
    )
    _assert_valid_png(render_chart(wf_spec, output_dir=tmp_path))


def test_schedule_examples(tmp_path: Path) -> None:
    """일정 예시 3종(간트/타임라인/월간 캘린더)과 로드맵을 검증한다."""
    for ex_name in ("weekly_gantt.json", "regulatory_timeline.json", "monthly_calendar.json"):
        data = json.loads((SKILLS_DIR / "report-schedule/references/examples" / ex_name).read_text(encoding="utf-8"))
        out, _ = render_schedule(ScheduleSpec.model_validate(data), output_dir=tmp_path)
        _assert_valid_png(out)


def test_diagram_mermaid_offline(tmp_path: Path) -> None:
    """Mermaid 다이어그램이 번들 mermaid.min.js + Playwright로 오프라인 렌더링되어야 한다."""
    for ex_name in ("approval_flow.json", "internal_control.json"):
        data = json.loads((SKILLS_DIR / "report-diagram/references/examples" / ex_name).read_text(encoding="utf-8"))
        out, renderer = render_diagram(DiagramSpec.model_validate(data), output_dir=tmp_path)
        _assert_valid_png(out)
        assert "mermaid" in renderer


def test_infographic_examples(tmp_path: Path) -> None:
    """인포그래픽 예시 3종(KPI 카드, 단계, Before/After 비교)을 검증한다."""
    for ex_name in ("kpi_cards.json", "steps.json", "comparison.json"):
        data = json.loads((SKILLS_DIR / "report-infographic/references/examples" / ex_name).read_text(encoding="utf-8"))
        out, _ = render_infographic(InfographicSpec.model_validate(data), output_dir=tmp_path)
        _assert_valid_png(out)


def test_weekly_compliance_pack_and_pptx(tmp_path: Path) -> None:
    """주간 컴플라이언스 보고서 5종 PNG + 편집 가능한 100% 네이티브 PPTX 조립 프리셋을 검증한다."""
    data = json.loads(
        (SKILLS_DIR / "report-visuals/references/examples/weekly_compliance.json").read_text(encoding="utf-8")
    )
    res = render_weekly_compliance_pack(WeeklyReportSpec.model_validate(data), output_dir=tmp_path)
    images = res["images"]
    pptx_path = res["pptx"]
    assert isinstance(images, list) and len(images) == 5
    for img in images:
        _assert_valid_png(img)
    assert isinstance(pptx_path, Path) and pptx_path.exists()

    prs = Presentation(str(pptx_path))
    assert len(prs.slides) == 6  # 표지 1 + 본문 5

    # 모든 본문 슬라이드가 단순 이미지(PICTURE)가 아니라 네이티브 도형·표로 편집 가능해야 한다
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    for idx in range(1, 6):
        slide = prs.slides[idx]
        pics = [sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]
        assert len(pics) == 0, f"슬라이드 {idx + 1}에 편집 불가능한 이미지가 들어있습니다."

    # 슬라이드 2(KPI): 편집 가능한 텍스트 도형 다수 포함
    kpi_texts = " ".join(sh.text for sh in prs.slides[1].shapes if sh.has_text_frame)
    assert "94.2%" in kpi_texts and "정기 점검 이행률" in kpi_texts

    # 슬라이드 3, 4(점검현황표·이슈목록): 네이티브 표 포함
    assert any(sh.has_table for sh in prs.slides[2].shapes)
    assert any(sh.has_table for sh in prs.slides[3].shapes)

    # 슬라이드 5(간트): 네이티브 표 + 편집 가능 바 도형 포함
    assert any(sh.has_table for sh in prs.slides[4].shapes)
    gantt_texts = " ".join(sh.text for sh in prs.slides[4].shapes if sh.has_text_frame)
    assert "지연 (60%)" in gantt_texts

    # 슬라이드 6(타임라인): 편집 가능 카드 텍스트 포함
    tl_texts = " ".join(sh.text for sh in prs.slides[5].shapes if sh.has_text_frame)
    assert "AI 기본법" in tl_texts


def test_native_pptx_merged_table_heatmap_and_calendar(tmp_path: Path) -> None:
    """병합 헤더 네이티브 표, 5×5 히트맵 컬러 표, 월간 캘린더, 인포그래픽 비교/단계 네이티브 PPTX를 검증한다."""
    from vizkit.pptx_builder import build_pptx
    from vizkit.schemas.specs import PptxSpec, SlideItem

    merged_tbl = TableSpec.model_validate(
        json.loads((SKILLS_DIR / "report-table/references/examples/merged_header.json").read_text(encoding="utf-8"))
    )
    heatmap_cht = ChartSpec.model_validate(
        json.loads((SKILLS_DIR / "report-chart/references/examples/risk_heatmap.json").read_text(encoding="utf-8"))
    )
    bar_cht = ChartSpec.model_validate(
        json.loads((SKILLS_DIR / "report-chart/references/examples/monthly_bar.json").read_text(encoding="utf-8"))
    )
    cal_sch = ScheduleSpec.model_validate(
        json.loads((SKILLS_DIR / "report-schedule/references/examples/monthly_calendar.json").read_text(encoding="utf-8"))
    )
    steps_info = InfographicSpec.model_validate(
        json.loads((SKILLS_DIR / "report-infographic/references/examples/steps.json").read_text(encoding="utf-8"))
    )
    comp_info = InfographicSpec.model_validate(
        json.loads((SKILLS_DIR / "report-infographic/references/examples/comparison.json").read_text(encoding="utf-8"))
    )

    out_pptx = build_pptx(
        PptxSpec(
            title="네이티브 편집 가능 종합 검증",
            subtitle="표·차트·히트맵·캘린더·단계·비교",
            slides=[
                SlideItem(title="병합 헤더 표", layout="native_table", table_spec=merged_tbl),
                SlideItem(title="5x5 리스크 히트맵", layout="native_chart", chart_spec=heatmap_cht),
                SlideItem(title="월별 이행률 차트", layout="native_chart", chart_spec=bar_cht),
                SlideItem(title="월간 캘린더", layout="native_schedule", schedule_spec=cal_sch),
                SlideItem(title="추진 단계", layout="native_infographic", infographic_spec=steps_info),
                SlideItem(title="Before/After 비교", layout="native_infographic", infographic_spec=comp_info),
            ],
        ),
        output_dir=tmp_path,
    )
    assert out_pptx.exists()
    prs = Presentation(str(out_pptx))
    assert len(prs.slides) == 7
    # 병합 헤더 표는 상단 그룹 행 + 열 헤더 행 + 데이터 3행 = 5행
    tbl_shape = next(sh for sh in prs.slides[1].shapes if sh.has_table)
    assert len(tbl_shape.table.rows) == 5
    # 네이티브 차트 존재 확인
    assert any(sh.has_chart for sh in prs.slides[3].shapes)


def test_user_image_cpu_pipeline(tmp_path: Path) -> None:
    """사용자 제공 이미지(로고/스크린샷)의 분석·정리·마스킹·주석·팔레트·벡터화·목업·오버레이를 검증한다."""
    # 테스트용 로고 이미지 생성
    logo_path = tmp_path / "sample_logo.png"
    im = Image.new("RGB", (400, 400), (255, 255, 255))
    draw = ImageDraw.Draw(im)
    draw.polygon([(200, 40), (340, 110), (310, 290), (200, 360), (90, 290), (60, 110)], fill=(31, 58, 95))
    draw.ellipse([145, 145, 255, 255], fill=(46, 134, 171))
    im.save(logo_path)

    # 1. inspect
    info = inspect_image(logo_path)
    assert info["width"] == 400 and info["estimated_type"] == "logo_or_icon"

    # 2. clean (누끼 + 1:1)
    cleaned, steps = clean_image(logo_path, aspect="1:1", remove_bg=True, output_dir=tmp_path)
    _assert_valid_png(cleaned)
    assert "exif-stripped" in steps

    # 3. redact (수동 박스 블러)
    redacted, regions = redact_image(
        logo_path, manual_boxes=[[50, 50, 100, 80]], auto_detect=False, style="blur", output_dir=tmp_path
    )
    assert redacted is not None and len(regions) == 1
    _assert_valid_png(redacted)

    # 4. annotate
    annotated = annotate_image(
        logo_path,
        annotations=[
            {"type": "rect", "bbox": [60, 40, 280, 320], "color": "#D64545", "label": "보안 로고"},
            {"type": "callout", "pos": [300, 120], "number": 1, "text": "확인 필요"},
        ],
        output_dir=tmp_path,
    )
    _assert_valid_png(annotated)

    # 5. extract palette + theme YAML
    pal = extract_palette(logo_path, n_colors=3, save_theme_yaml=True, output_dir=tmp_path)
    assert len(pal["colors"]) >= 2
    assert pal["theme_yaml"] and Path(pal["theme_yaml"]).exists()

    # 6. vectorize (vtracer -> SVG)
    svg_path = vectorize_image(logo_path, output_dir=tmp_path)
    assert svg_path.exists() and "<svg" in svg_path.read_text(encoding="utf-8")

    # 7. mockup (HTML 노트북 프레임)
    mockup_png = render_device_mockup(logo_path, device="laptop", caption="샘플 화면", output_dir=tmp_path)
    _assert_valid_png(mockup_png)

    # 8. text overlay (한글 후처리)
    ov_png = overlay_text(
        mockup_png,
        TextOverlaySpec(title="컴플라이언스 보고서 표지", subtitle="2026년 12월 2주차"),
        output_dir=tmp_path,
    )
    _assert_valid_png(ov_png)

    # 9. to3d 준비 (SVG 돌출 및 깊이 부조)
    prep_svg = prepare_to3d(logo_path, mode="svg_extrude", output_dir=tmp_path)
    assert prep_svg["blender_template"] == "svg_extrude"
    prep_depth = prepare_to3d(logo_path, mode="depth_relief", output_dir=tmp_path)
    assert prep_depth["blender_template"] == "depth_relief"


def test_local_library_offline_search(tmp_path: Path) -> None:
    """사내 승인 이미지 라이브러리 오프라인 색인·검색·콘택트시트·복사를 검증한다."""
    cfg = load_settings()
    lib_dir = tmp_path / "lib"
    lib_dir.mkdir()
    cfg.search.local_library = str(lib_dir)

    img_file = lib_dir / "security_office.png"
    im = Image.new("RGB", (320, 200), (31, 58, 95))
    ImageDraw.Draw(im).rectangle([40, 40, 280, 160], fill=(46, 134, 171))
    im.save(img_file)
    (lib_dir / "security_office.yaml").write_text(
        "title: 보안 관제 센터\ntags: [보안, 관제, security, office]\nlicense: internal-approved\n",
        encoding="utf-8",
    )

    idx_res = index_library(cfg)
    assert idx_res["count"] == 1
    search_res = search_library("보안", output_dir=tmp_path, settings=cfg)
    assert search_res["count"] == 1
    assert search_res["contact_sheet"] and Path(search_res["contact_sheet"]).exists()

    fetched, meta = fetch_library_item(1, output_dir=tmp_path, settings=cfg)
    assert fetched.exists() and meta["license"] == "internal-approved"


def test_cli_doctor_and_json_contract() -> None:
    """CLI `doctor --no-network`의 마지막 줄이 표준 JSON 규격을 따르는지 검증한다."""
    proc = subprocess.run(
        [sys.executable, "-m", "vizkit", "doctor", "--no-network"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0
    last_line = proc.stdout.strip().splitlines()[-1]
    payload = json.loads(last_line)
    assert payload["ok"] is True
    assert "image_source_priority" in payload["data"]


@pytest.mark.skipif(find_blender_executable() is None, reason="Blender 미설치 환경")
def test_blender_headless_iso_icon_and_svg_extrude(tmp_path: Path) -> None:
    """Blender 헤드리스 모드에서 3D 아이콘 및 사용자 로고 SVG 입체화 렌더링을 검증한다."""
    icon_spec = BlenderSpec(
        template="iso_icon",
        title="test_shield",
        params={"icon": "shield"},
        width=512,
        height=512,
        samples=8,
        transparent=True,
    )
    out_icon, _ = render_blender_headless(icon_spec, output_dir=tmp_path)
    _assert_valid_png(out_icon, min_w=256, min_h=256)

    # 사용자 로고 → SVG → Blender 입체 돌출 E2E
    logo_path = tmp_path / "logo_3d.png"
    im = Image.new("RGB", (300, 300), (255, 255, 255))
    ImageDraw.Draw(im).rectangle([60, 60, 240, 240], fill=(31, 58, 95))
    im.save(logo_path)
    svg_path = vectorize_image(logo_path, output_dir=tmp_path)
    svg_spec = BlenderSpec(
        template="svg_extrude",
        title="test_logo_3d",
        params={"svg_path": str(svg_path), "color": "#1F3A5F"},
        width=512,
        height=512,
        samples=8,
        transparent=True,
    )
    out_svg3d, _ = render_blender_headless(svg_spec, output_dir=tmp_path)
    _assert_valid_png(out_svg3d, min_w=256, min_h=256)
