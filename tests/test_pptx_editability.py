"""PPTX 텍스트 편집 가능성 통합 테스트: 네이티브 다이어그램·주석·오버레이·표지·복합2단·표분할·차트개선."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

from vizkit.pptx_builder import (
    build_annotated_image_pptx,
    build_overlay_image_pptx,
    build_pptx,
    build_single_chart_pptx,
    build_single_diagram_pptx,
    build_single_schedule_pptx,
    build_single_table_pptx,
)
from vizkit.schemas.specs import (
    ChartSeries,
    ChartSpec,
    DiagramSpec,
    PptxSpec,
    ScheduleSpec,
    ScheduleTask,
    SlideItem,
    TableSpec,
    TextOverlaySpec,
)


def _slide_all_text(slide) -> str:
    parts: list[str] = []
    for shp in slide.shapes:
        if shp.has_text_frame and shp.text_frame.text.strip():
            parts.append(shp.text_frame.text.strip())
        if shp.has_table:
            for row in shp.table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        parts.append(cell.text.strip())
    return "\n".join(parts)


def test_native_diagram_pptx_has_editable_shapes_and_text(tmp_path: Path) -> None:
    """Mermaid 다이어그램이 PNG 이미지가 아닌 편집 가능한 PowerPoint 도형·화살표·텍스트로 생성되어야 한다."""
    spec = DiagramSpec(
        title="승인 결재 프로세스",
        preset="approval_flow",
        editable_pptx=True,
    )
    out_pptx = build_single_diagram_pptx(spec, output_dir=tmp_path)
    assert out_pptx.exists()

    prs = Presentation(str(out_pptx))
    assert len(prs.slides) == 2
    slide = prs.slides[1]
    # 이미지(PICTURE)로 통째 삽입되지 않고 네이티브 도형/커넥터로 구성되어야 함
    picture_shapes = [s for s in slide.shapes if s.shape_type == MSO_SHAPE_TYPE.PICTURE]
    assert len(picture_shapes) == 0
    assert len(slide.shapes) >= 12

    all_txt = _slide_all_text(slide)
    assert "기안 부서" in all_txt
    assert "준법감시인 최종 결재" in all_txt
    assert "적합" in all_txt


def test_native_table_pagination_in_pptx(tmp_path: Path) -> None:
    """rows_per_page가 지정된 긴 표는 여러 네이티브 표 슬라이드로 자동 분할되어야 한다."""
    spec = TableSpec(
        title="대량 점검 현황표",
        preset="compliance_status",
        rows_per_page=2,
        rows=[
            {"item": f"점검항목 {i}", "owner": "컴플라이언스팀", "due_date": "2026-12-15", "status": "🟢 정상", "note": "완료"}
            for i in range(1, 6)
        ],
    )
    out_pptx = build_single_table_pptx(spec, output_dir=tmp_path)
    prs = Presentation(str(out_pptx))
    # 표지 1장 + 5행 / 2행 = 3페이지 → 총 4장
    assert len(prs.slides) == 4
    assert "(1/3)" in _slide_all_text(prs.slides[1])
    assert "(3/3)" in _slide_all_text(prs.slides[3])
    for idx in (1, 2, 3):
        assert any(s.has_table for s in prs.slides[idx].shapes)


def test_native_chart_unit_axes_target_pie_and_waterfall(tmp_path: Path) -> None:
    """네이티브 차트의 단위·축 제목·목표 기준선·파이 색상·워터폴 누적 막대를 검증한다."""
    bar_spec = ChartSpec(
        title="월별 이행률 추이",
        chart_type="bar",
        categories=["9월", "10월", "11월", "12월"],
        series=[ChartSeries(name="이행률", values=[86.0, 89.5, 92.0, 95.0])],
        x_label="점검 월",
        y_label="이행률",
        unit="%",
        target_line=90.0,
        target_label="목표 기준",
    )
    bar_pptx = build_single_chart_pptx(bar_spec, output_dir=tmp_path)
    prs_bar = Presentation(str(bar_pptx))
    slide_bar = prs_bar.slides[1]
    chart_shapes = [s for s in slide_bar.shapes if s.has_chart]
    assert len(chart_shapes) == 1
    ch = chart_shapes[0].chart
    assert ch.category_axis.has_title
    assert ch.value_axis.has_title
    assert "%" in ch.plots[0].data_labels.number_format
    assert "목표 기준" in _slide_all_text(slide_bar)

    # 워터폴(3개 시리즈: 투명기준 + 증가/합계 + 감소)
    wf_spec = ChartSpec(
        title="이슈 건수 증감",
        chart_type="waterfall",
        categories=["기초", "신규", "조치", "합계"],
        series=[ChartSeries(name="건수", values=[10, 4, -8, 6])],
        unit="건",
    )
    wf_pptx = build_single_chart_pptx(wf_spec, output_dir=tmp_path)
    prs_wf = Presentation(str(wf_pptx))
    wf_chart = [s for s in prs_wf.slides[1].shapes if s.has_chart][0].chart
    assert len(wf_chart.series) == 3

    # 도넛(슬라이스별 색상 지정 오류 없이 생성)
    donut_spec = ChartSpec(
        title="이슈 유형 비중",
        chart_type="donut",
        categories=["접근통제", "개인정보", "외주관리"],
        series=[ChartSeries(name="건수", values=[12, 8, 5])],
        unit="건",
    )
    donut_pptx = build_single_chart_pptx(donut_spec, output_dir=tmp_path)
    assert donut_pptx.exists()


def test_annotated_image_overlay_cover_and_split_content_pptx(tmp_path: Path) -> None:
    """스크린샷 주석·오버레이·표지 배경·복합 2단 슬라이드의 텍스트가 모두 네이티브 편집 가능해야 한다."""
    sample_img = tmp_path / "screen.png"
    im = Image.new("RGB", (1000, 600), (242, 246, 252))
    draw = ImageDraw.Draw(im)
    draw.rectangle([40, 40, 960, 120], fill=(31, 58, 95))
    im.save(sample_img)

    # 1. 네이티브 주석 PPTX
    ann_pptx = build_annotated_image_pptx(
        sample_img,
        annotations=[
            {"type": "rect", "bbox": [100, 150, 300, 120], "label": "미승인 계정"},
            {"type": "arrow", "from": [420, 200], "to": [560, 260]},
            {"type": "callout", "pos": [600, 260], "number": 1, "text": "즉시 회수 필요"},
        ],
        title="접근권한 증빙 주석",
        output_dir=tmp_path,
    )
    prs_ann = Presentation(str(ann_pptx))
    ann_txt = _slide_all_text(prs_ann.slides[1])
    assert "미승인 계정" in ann_txt
    assert "즉시 회수 필요" in ann_txt

    # 2. 배경 이미지 + 네이티브 텍스트 오버레이 + 표지 배경
    ov_pptx = build_overlay_image_pptx(
        sample_img,
        TextOverlaySpec(title="2026년 4분기 보고", subtitle="정보보호 및 내부통제", position="bottom_left"),
        output_dir=tmp_path,
    )
    prs_ov = Presentation(str(ov_pptx))
    assert "2026년 4분기 보고" in _slide_all_text(prs_ov.slides[0])
    assert "정보보호 및 내부통제" in _slide_all_text(prs_ov.slides[1])

    # 3. 복합 2단 슬라이드(좌측 이미지 + 우측 편집 가능 불릿)
    deck = build_pptx(
        PptxSpec(
            title="복합 레이아웃 덱",
            cover_image=str(sample_img),
            slides=[
                SlideItem(
                    title="시스템 점검 요약",
                    layout="split_content",
                    images=[str(sample_img)],
                    captions=["내부통제 대시보드"],
                    right_title="핵심 조치 사항",
                    bullets=["퇴사자 계정 24시간 내 회수", "백업 로그 주간 자동 검증"],
                )
            ],
        ),
        output_dir=tmp_path,
    )
    prs_deck = Presentation(str(deck))
    split_txt = _slide_all_text(prs_deck.slides[1])
    assert "핵심 조치 사항" in split_txt
    assert "퇴사자 계정 24시간 내 회수" in split_txt
    assert "내부통제 대시보드" in split_txt


def test_native_gantt_legend_uses_distinct_colored_swatches(tmp_path: Path) -> None:
    """네이티브 간트 슬라이드의 범례는 단색 ■ 텍스트가 아닌 개별 컬러 도형 스와치로 구성되어야 한다."""
    spec = ScheduleSpec(
        title="간트 컬러 범례 검증",
        schedule_type="gantt",
        today="2026-12-11",
        show_kr_holidays=True,
        tasks=[
            ScheduleTask(id="T1", name="진행 작업", start="2026-12-09", end="2026-12-13", progress=50),
            ScheduleTask(id="T2", name="완료 작업", start="2026-12-08", end="2026-12-10", progress=100, status="done"),
        ],
    )
    out_pptx = build_single_schedule_pptx(spec, output_dir=tmp_path)
    prs = Presentation(str(out_pptx))
    slide = prs.slides[1]
    all_txt = _slide_all_text(slide)
    assert "■" not in all_txt
    assert "진행중" in all_txt and "완료" in all_txt and "마일스톤" in all_txt and "공휴일" in all_txt

    # 하단 범례 스와치 도형들이 최소 5종 이상의 서로 다른 RGB 색상으로 채워져 있어야 함
    legend_colors: set[str] = set()
    for shp in slide.shapes:
        if shp.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and 0.10 <= shp.width.inches <= 0.22 and 0.10 <= shp.height.inches <= 0.22:
            if shp.top.inches >= 2.5:
                legend_colors.add(str(shp.fill.fore_color.rgb))
    assert len(legend_colors) >= 5
