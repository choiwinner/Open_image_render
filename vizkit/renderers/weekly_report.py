"""주간 컴플라이언스 보고서 패키지 프리셋(5종 비주얼 + 편집 가능 네이티브 PPTX 자동 조립)."""

from __future__ import annotations

from pathlib import Path

from vizkit.config import Settings, load_settings
from vizkit.pptx_builder import build_pptx
from vizkit.renderers.infographic import render_infographic
from vizkit.renderers.schedule import render_schedule
from vizkit.renderers.table import render_table
from vizkit.schemas.specs import (
    InfographicSpec,
    PptxSpec,
    ScheduleSpec,
    SlideItem,
    TableSpec,
    WeeklyReportSpec,
)
from vizkit.theme.loader import Theme, load_theme


def render_weekly_compliance_pack(
    spec: WeeklyReportSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> dict[str, list[Path] | Path | None]:
    """주간 컴플라이언스 보고서 5종(KPI·점검현황표·이슈목록·차주일정·규제동향)과 PPTX를 일괄 생성한다.

    - PNG 5장: Confluence·사내 위키·메신저·메일 붙여넣기용
    - PPTX: 기본값(editable_pptx=True)으로 모든 슬라이드를 PowerPoint 네이티브 도형·표로 생성하여
      PowerPoint에서 글자·수치·막대 일정을 직접 클릭해 편집할 수 있다.
    """
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)

    kpi_spec = InfographicSpec(
        title=f"{spec.report_title} — 핵심 지표 요약",
        subtitle=f"{spec.department} · 기준일 {spec.report_date}",
        layout="kpi_cards",
        items=spec.kpi_items,
        footnote="자동 생성: vizkit 주간 컴플라이언스 보고서 프리셋",
    )
    status_spec = TableSpec(
        title="금주 컴플라이언스 점검 현황",
        subtitle=f"기준일: {spec.report_date}",
        preset="compliance_status",
        rows=spec.status_rows,
        footnote="상태 기준: 🟢 정상/완료 · 🟡 주의/진행중 · 🔴 지연/미흡",
    )
    issue_spec = TableSpec(
        title="주요 이슈 및 시정조치 현황",
        subtitle=f"기준일: {spec.report_date}",
        preset="issue_tracker",
        rows=spec.issue_rows,
        footnote="심각도 🔴 항목은 차주 준법감시인 우선 보고 대상",
    )
    gantt_spec = ScheduleSpec(
        title="차주 주요 점검·보고 일정",
        subtitle=f"기준일: {spec.report_date}",
        schedule_type="gantt",
        tasks=spec.next_week_tasks,
        today=spec.report_date,
        show_kr_holidays=True,
        show_iso_week=True,
    )
    timeline_spec = ScheduleSpec(
        title="주요 법령·규제 동향 타임라인",
        subtitle=f"{spec.department} 모니터링 요약",
        schedule_type="timeline",
        events=spec.regulatory_events,
        show_iso_week=True,
    )

    # Confluence·문서 첨부용 고해상도 PNG 5종 생성
    kpi_path, _ = render_infographic(kpi_spec, theme=th, output_dir=output_dir, settings=cfg)
    status_paths, _ = render_table(status_spec, theme=th, output_dir=output_dir, settings=cfg)
    issue_paths, _ = render_table(issue_spec, theme=th, output_dir=output_dir, settings=cfg)
    gantt_path, _ = render_schedule(gantt_spec, theme=th, output_dir=output_dir, settings=cfg)
    timeline_path, _ = render_schedule(timeline_spec, theme=th, output_dir=output_dir, settings=cfg)

    images = [kpi_path, *status_paths, *issue_paths, gantt_path, timeline_path]
    pptx_path: Path | None = None

    if spec.build_pptx:
        if spec.editable_pptx:
            slides = [
                SlideItem(
                    title="1. 금주 컴플라이언스 핵심 지표",
                    subtitle=f"{spec.department} · 기준일 {spec.report_date}",
                    layout="native_infographic",
                    infographic_spec=kpi_spec,
                    attribution=kpi_spec.footnote,
                    notes="편집 가능한 네이티브 KPI 카드 슬라이드",
                ),
                SlideItem(
                    title="2. 금주 점검 현황 (RAG)",
                    subtitle="항목별 준수 및 이행 상태 (PowerPoint에서 직접 편집 가능)",
                    layout="native_table",
                    table_spec=status_spec,
                    attribution=status_spec.footnote,
                    notes="편집 가능한 네이티브 점검 현황표",
                ),
                SlideItem(
                    title="3. 주요 이슈 및 시정조치",
                    subtitle="미결 이슈별 조치 기한 및 진행 현황",
                    layout="native_table",
                    table_spec=issue_spec,
                    attribution=issue_spec.footnote,
                    notes="편집 가능한 네이티브 이슈 트래커",
                ),
                SlideItem(
                    title="4. 차주 점검·보고 일정",
                    subtitle="대한민국 공휴일 및 ISO 주차 반영 (막대·텍스트 직접 편집 가능)",
                    layout="native_schedule",
                    schedule_spec=gantt_spec,
                    notes="편집 가능한 네이티브 간트 일정",
                ),
                SlideItem(
                    title="5. 주요 규제 동향 타임라인",
                    subtitle="시행 예정 법령 및 감독기관 가이드라인",
                    layout="native_schedule",
                    schedule_spec=timeline_spec,
                    notes="편집 가능한 네이티브 타임라인",
                ),
            ]
        else:
            slides = [
                SlideItem(
                    title="1. 금주 컴플라이언스 핵심 지표",
                    subtitle=f"{spec.department} · {spec.report_date}",
                    layout="single",
                    images=[str(kpi_path)],
                    notes="주간 컴플라이언스 요약 KPI 카드 (이미지)",
                ),
                SlideItem(
                    title="2. 금주 점검 현황 (RAG)",
                    subtitle="항목별 준수 및 이행 상태",
                    layout="single",
                    images=[str(status_paths[0])],
                    notes="점검 현황표 (이미지)",
                ),
                SlideItem(
                    title="3. 주요 이슈 및 시정조치",
                    subtitle="미결 이슈별 조치 기한 및 진행 현황",
                    layout="single",
                    images=[str(issue_paths[0])],
                    notes="이슈 트래커 (이미지)",
                ),
                SlideItem(
                    title="4. 차주 점검·보고 일정",
                    subtitle="대한민국 공휴일 및 ISO 주차 반영",
                    layout="single",
                    images=[str(gantt_path)],
                    notes="차주 간트 일정 (이미지)",
                ),
                SlideItem(
                    title="5. 주요 규제 동향 타임라인",
                    subtitle="시행 예정 법령 및 감독기관 가이드라인",
                    layout="single",
                    images=[str(timeline_path)],
                    notes="규제 동향 타임라인 (이미지)",
                ),
            ]

        pptx_path = build_pptx(
            PptxSpec(
                title=spec.report_title,
                subtitle=f"{spec.department} | {spec.report_date}",
                template_path=spec.template_path,
                slides=slides,
            ),
            theme=th,
            output_dir=output_dir,
            settings=cfg,
        )

    return {
        "images": images,
        "pptx": pptx_path,
    }
