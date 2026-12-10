"""보고서 비주얼 생성용 Pydantic 스키마 정의."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


# ============================================================
# 1. 표 (Table)
# ============================================================
class TableColumn(BaseModel):
    """표 열 정의."""

    key: str = Field(..., description="행 딕셔너리에서 값을 꺼낼 키")
    label: str = Field(..., description="화면에 표시할 헤더 이름")
    align: Literal["left", "center", "right"] = Field(default="left", description="정렬 방향")
    width: str | None = Field(default=None, description="CSS 너비(예: '18%', '120px')")
    format: Literal["text", "number", "percent", "currency", "rag", "badge"] = Field(
        default="text", description="값 서식 유형"
    )
    group: str | None = Field(default=None, description="상위 병합 헤더 이름(선택)")


class TableSpec(BaseModel):
    """표 렌더링 명세."""

    title: str = Field(..., description="표 제목")
    subtitle: str | None = Field(default=None, description="표 부제 또는 기준일")
    preset: Literal["custom", "compliance_status", "issue_tracker", "risk_register", "checklist"] = Field(
        default="custom", description="컴플라이언스/보고서 기본 프리셋"
    )
    columns: list[TableColumn] = Field(default_factory=list, description="열 정의 목록")
    rows: list[dict[str, Any]] = Field(default_factory=list, description="표 데이터 행 목록")
    source_file: str | None = Field(
        default=None, description="CSV 또는 XLSX 입력 파일 경로(rows 대신 사용 가능)"
    )
    striped: bool = Field(default=True, description="행 줄무늬 적용 여부")
    rows_per_page: int | None = Field(
        default=None, ge=1, description="긴 표를 페이지당 N행으로 자동 분할(선택)"
    )
    footnote: str | None = Field(default=None, description="하단 각주/출처")
    width: int = Field(default=1280, ge=480, le=2400, description="렌더 캔버스 너비(px)")
    editable_pptx: bool = Field(default=False, description="편집 가능한 네이티브 PPTX 표 동시 생성")


# ============================================================
# 2. 차트 (Chart)
# ============================================================
class ChartSeries(BaseModel):
    """차트 계열 데이터."""

    name: str = Field(..., description="계열 이름")
    values: list[float] = Field(..., description="카테고리별 수치 목록")
    color: str | None = Field(default=None, description="계열 색상 HEX(미지정 시 테마 자동)")


class ChartSpec(BaseModel):
    """차트 렌더링 명세."""

    title: str = Field(..., description="차트 제목")
    subtitle: str | None = Field(default=None, description="차트 부제")
    chart_type: Literal[
        "bar", "stacked_bar", "barh", "line", "pie", "donut", "sparkline", "heatmap", "waterfall"
    ] = Field(default="bar", description="차트 유형")
    engine: Literal["matplotlib", "plotly"] = Field(default="matplotlib", description="렌더링 엔진")
    categories: list[str] = Field(default_factory=list, description="X축 또는 항목 라벨")
    series: list[ChartSeries] = Field(default_factory=list, description="데이터 계열 목록")
    # 히트맵 전용 (행 라벨 × 열 라벨 × 2차원 수치)
    y_labels: list[str] = Field(default_factory=list, description="히트맵 Y축 라벨")
    matrix: list[list[float]] = Field(default_factory=list, description="히트맵 2차원 행렬 값")
    x_label: str | None = Field(default=None, description="X축 제목")
    y_label: str | None = Field(default=None, description="Y축 제목")
    unit: str = Field(default="", description="수치 단위(예: '%', '건', '억원')")
    target_line: float | None = Field(default=None, description="목표 기준선 값(선택)")
    target_label: str = Field(default="목표", description="목표 기준선 라벨")
    show_values: bool = Field(default=True, description="데이터 라벨 표시 여부")
    size_preset: Literal["full", "half", "third", "wide_banner", "square"] = Field(
        default="full", description="16:9 슬라이드 크기 프리셋"
    )
    footnote: str | None = Field(default=None, description="하단 각주")
    editable_pptx: bool = Field(default=False, description="네이티브 PPTX 차트 동시 생성")


# ============================================================
# 3. 일정 (Schedule)
# ============================================================
class ScheduleTask(BaseModel):
    """간트·로드맵 작업 항목."""

    id: str = Field(default="", description="작업 ID")
    name: str = Field(..., description="작업명")
    owner: str = Field(default="", description="담당자/부서")
    group: str = Field(default="기본", description="스윔레인 또는 단계 그룹")
    start: str = Field(..., description="시작일 (YYYY-MM-DD)")
    end: str = Field(..., description="종료일 (YYYY-MM-DD)")
    progress: int = Field(default=0, ge=0, le=100, description="진척률 (0~100)")
    status: Literal["normal", "delayed", "done", "milestone", "risk"] = Field(
        default="normal", description="작업 상태"
    )
    depends_on: list[str] = Field(default_factory=list, description="선행 작업 ID 목록")


class TimelineEvent(BaseModel):
    """타임라인/캘린더 이벤트 항목."""

    date: str = Field(..., description="일자 (YYYY-MM-DD)")
    title: str = Field(..., description="이벤트 제목")
    description: str = Field(default="", description="세부 내용")
    category: str = Field(default="일반", description="분류(규제/점검/보고/마감 등)")
    status: Literal["green", "amber", "red", "gray"] = Field(default="green", description="강조 색상")


class ScheduleSpec(BaseModel):
    """일정(간트·타임라인·캘린더·로드맵) 명세."""

    title: str = Field(..., description="일정 제목")
    subtitle: str | None = Field(default=None, description="부제 또는 대상 기간")
    schedule_type: Literal["gantt", "timeline", "calendar", "roadmap"] = Field(
        default="gantt", description="일정 유형"
    )
    tasks: list[ScheduleTask] = Field(default_factory=list, description="간트/로드맵 작업 목록")
    events: list[TimelineEvent] = Field(default_factory=list, description="타임라인/캘린더 이벤트 목록")
    today: str | None = Field(default=None, description="오늘 기준선 일자 (YYYY-MM-DD, 미지정 시 실행일)")
    year_month: str | None = Field(default=None, description="월간 캘린더 대상 월 (YYYY-MM)")
    show_kr_holidays: bool = Field(default=True, description="한국 공휴일 음영 표시")
    show_iso_week: bool = Field(default=True, description="ISO 주차 표기")
    highlight_delayed: bool = Field(default=True, description="지연 작업 자동 강조")
    width: int = Field(default=1440, ge=640, le=2400, description="캔버스 너비(px)")
    footnote: str | None = Field(default=None, description="하단 각주")
    editable_pptx: bool = Field(default=False, description="편집 가능한 네이티브 PPTX 일정 슬라이드 동시 생성")


# ============================================================
# 4. 다이어그램 (Diagram)
# ============================================================
class DiagramSpec(BaseModel):
    """다이어그램(Mermaid / Graphviz / D2) 명세."""

    title: str = Field(..., description="다이어그램 제목")
    subtitle: str | None = Field(default=None, description="부제")
    engine: Literal["mermaid", "graphviz", "d2"] = Field(default="mermaid", description="렌더링 엔진")
    preset: Literal["custom", "approval_flow", "internal_control", "org_chart", "raci"] = Field(
        default="custom", description="컴플라이언스/보고서 기본 프리셋"
    )
    source: str = Field(default="", description="Mermaid / DOT / D2 소스 텍스트")
    source_file: str | None = Field(default=None, description="외부 소스 파일 경로(.mmd/.dot/.d2)")
    width: int = Field(default=1440, ge=640, le=2400, description="캔버스 너비(px)")
    transparent: bool = Field(default=False, description="투명 배경 여부")
    footnote: str | None = Field(default=None, description="하단 각주")
    editable_pptx: bool = Field(
        default=False,
        description="편집 가능한 네이티브 PPTX 다이어그램(도형·커넥터·텍스트) 동시 생성",
    )


# ============================================================
# 5. 인포그래픽 (Infographic)
# ============================================================
class InfographicItem(BaseModel):
    """인포그래픽 개별 카드/단계/항목."""

    title: str = Field(..., description="항목 제목")
    value: str = Field(default="", description="핵심 수치 또는 키워드")
    delta: str = Field(default="", description="증감 또는 보조 상태 문구(예: '+3.2%p')")
    description: str = Field(default="", description="세부 설명")
    icon: str = Field(default="shield", description="아이콘 이름 또는 한글 키워드(예: '보안', '점검')")
    status: Literal["primary", "accent", "green", "amber", "red", "gray"] = Field(
        default="primary", description="강조 색상"
    )
    bullets: list[str] = Field(default_factory=list, description="항목 내 불릿 목록(비교/체크리스트용)")


class InfographicSpec(BaseModel):
    """인포그래픽 렌더링 명세."""

    title: str = Field(..., description="인포그래픽 제목")
    subtitle: str | None = Field(default=None, description="부제")
    layout: Literal["kpi_cards", "icon_columns", "steps", "comparison", "banner", "checklist"] = Field(
        default="kpi_cards", description="레이아웃 템플릿"
    )
    items: list[InfographicItem] = Field(..., min_length=1, description="표시할 항목 목록")
    columns: int | None = Field(default=None, ge=1, le=5, description="그리드 열 수(미지정 시 자동)")
    width: int = Field(default=1440, ge=640, le=2400, description="캔버스 너비(px)")
    scale: float = Field(default=2.0, ge=1.0, le=3.0, description="해상도 배율(2.0 또는 3.0)")
    transparent: bool = Field(default=False, description="투명 배경 PNG 출력 여부")
    footnote: str | None = Field(default=None, description="하단 각주")
    editable_pptx: bool = Field(default=False, description="편집 가능한 네이티브 PPTX 인포그래픽 슬라이드 동시 생성")


# ============================================================
# 6. AI 이미지 (AI Image)
# ============================================================
class TextOverlaySpec(BaseModel):
    """AI 이미지 후처리 한글 오버레이 설정."""

    title: str = Field(..., description="오버레이 제목 텍스트")
    subtitle: str | None = Field(default=None, description="오버레이 부제 텍스트")
    position: Literal["top", "center", "bottom", "bottom_left"] = Field(
        default="bottom_left", description="텍스트 배치 위치"
    )
    backdrop_opacity: float = Field(default=0.55, ge=0.0, le=0.95, description="배경 반투명 박스 불투명도")


class AIImageSpec(BaseModel):
    """AI 이미지 생성 명세."""

    prompt: str = Field(..., description="생성할 이미지 영문 프롬프트(글자 포함 금지)")
    negative_prompt: str = Field(
        default="text, letters, watermark, logo, signature, real person face, blurry, low quality",
        description="네거티브 프롬프트",
    )
    style_preset: Literal[
        "flat_corporate", "isometric", "minimal_line", "photo_office", "abstract_gradient", "custom"
    ] = Field(default="flat_corporate", description="보고서 스타일 프리셋")
    width: int = Field(default=1024, ge=512, le=2048, description="생성 너비(px)")
    height: int = Field(default=576, ge=512, le=2048, description="생성 높이(px)")
    num_images: int = Field(default=4, ge=1, le=4, description="후보 이미지 수")
    steps: int = Field(default=8, ge=1, le=50, description="추론 스텝 수")
    seed: int | None = Field(default=None, description="재현성 시드")
    model: str | None = Field(default=None, description="모델 ID(미지정 시 settings 기본 모델)")
    remove_bg: bool = Field(default=False, description="생성 후 배경 제거(BiRefNet)")
    upscale: bool = Field(default=False, description="업스케일 수행 여부")
    overlay: TextOverlaySpec | None = Field(default=None, description="한글 텍스트 후처리 오버레이")


# ============================================================
# 7. Blender 3D (Blender)
# ============================================================
class BlenderSpec(BaseModel):
    """Blender 3D 템플릿 렌더링 명세."""

    template: Literal[
        "iso_icon",
        "kpi_bars_3d",
        "product_mockup",
        "scene_lighting",
        "svg_extrude",
        "glb_showcase",
        "depth_relief",
        "screen_mockup",
    ] = Field(..., description="검증된 bpy 스크립트 템플릿")
    title: str = Field(default="3d_render", description="산출물 슬러그용 제목")
    params: dict[str, Any] = Field(default_factory=dict, description="템플릿별 파라미터")
    width: int = Field(default=1280, ge=320, le=3840, description="렌더 너비(px)")
    height: int = Field(default=720, ge=320, le=2160, description="렌더 높이(px)")
    samples: int = Field(default=32, ge=4, le=256, description="렌더 샘플 수")
    engine: Literal["BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"] | None = Field(
        default=None, description="렌더 엔진(미지정 시 자동 호환)"
    )
    transparent: bool = Field(default=True, description="투명 배경 렌더링 여부")


# ============================================================
# 7-2. Three.js 경량 3D / 텍스트 기반 3D 씬 (ThreeSpec)
# ============================================================
class ThreeLayerItem(BaseModel):
    """layered_arch 3D 계층 아키텍처의 개별 계층 항목."""

    title: str = Field(..., description="계층 제목(예: '1선 방어 · 현업 부서')")
    subtitle: str = Field(default="", description="세부 역할 또는 구성 요소 설명")
    icon: str = Field(default="shield", description="계층 위 3D 심볼 종류")
    color: str | None = Field(default=None, description="계층 색상 HEX(미지정 시 테마 팔레트 자동)")
    badge: str = Field(default="", description="보조 배지 문구(예: '1ST LINE', 'CORE')")


class ThreeBarItem(BaseModel):
    """kpi_bars_3d 3D 막대 그래프의 개별 항목."""

    label: str = Field(..., description="X축 항목 라벨")
    value: float = Field(..., description="막대 수치")
    sublabel: str = Field(default="", description="보조 문구(예: '+2.4%p')")
    color: str | None = Field(default=None, description="막대 색상 HEX(미지정 시 테마 자동)")


class ThreeSceneNode(BaseModel):
    """concept_scene / flow_3d의 개별 3D 노드 또는 단계."""

    title: str = Field(..., description="노드/단계 제목")
    subtitle: str = Field(default="", description="세부 설명")
    icon: str = Field(default="cube_core", description="노드 3D 심볼 종류")
    color: str | None = Field(default=None, description="강조 색상 HEX(미지정 시 테마 자동)")
    badge: str = Field(default="", description="배지 텍스트(예: 'STEP 01')")


class ThreeSpec(BaseModel):
    """Three.js 경량 3D 및 텍스트 기반 자동 3D 씬 명세."""

    title: str = Field(default="3D 비주얼", description="비주얼 제목")
    subtitle: str | None = Field(default=None, description="부제")
    template: Literal[
        "auto",
        "layered_arch",
        "kpi_bars_3d",
        "iso_icon",
        "svg_extrude",
        "screen_mockup",
        "concept_scene",
        "flow_3d",
    ] = Field(default="auto", description="Three.js 3D 템플릿(auto 시 text/입력 데이터로 자동 선택)")
    text: str | None = Field(
        default=None,
        description="자연어 텍스트 입력(내용을 분석해 알맞은 3D 씬·오브젝트·편집 가능 라벨을 자동 구성)",
    )
    layers: list[ThreeLayerItem] = Field(
        default_factory=list, description="layered_arch 계층 목록(상단→하단 순서)"
    )
    bars: list[ThreeBarItem] = Field(default_factory=list, description="kpi_bars_3d 막대 목록")
    unit: str = Field(default="", description="kpi_bars_3d 수치 단위(예: '%', '건')")
    target_line: float | None = Field(default=None, description="kpi_bars_3d 목표 기준 평면 값")
    nodes: list[ThreeSceneNode] = Field(
        default_factory=list, description="concept_scene / flow_3d 노드·단계 목록"
    )
    focal_icon: str | None = Field(
        default=None,
        description="iso_icon / concept_scene 중앙 3D 오브젝트(shield/lock/document/scale/server/cloud/database/globe/alert/cube_core/users/search)",
    )
    svg_path: str | None = Field(default=None, description="svg_extrude용 SVG 파일 경로")
    image_path: str | None = Field(default=None, description="screen_mockup용 스크린샷 경로")
    device: Literal["laptop", "monitor"] = Field(
        default="laptop", description="screen_mockup 3D 디바이스 유형"
    )
    params: dict[str, Any] = Field(default_factory=dict, description="템플릿별 추가 파라미터")
    camera_preset: Literal["isometric", "front_tilt", "hero_left", "hero_right", "top_angled"] = Field(
        default="isometric", description="카메라 시점 프리셋"
    )
    width: int = Field(default=1440, ge=480, le=2560, description="렌더 캔버스 너비(px)")
    height: int = Field(default=810, ge=360, le=1600, description="렌더 캔버스 높이(px)")
    transparent: bool = Field(default=False, description="투명 배경 PNG 출력 여부")
    export_html: bool = Field(default=False, description="인터랙티브 3D 단일 HTML 파일 함께 저장")
    editable_pptx: bool = Field(
        default=False,
        description="텍스트 분리형 편집 가능 PPTX(순수 3D PNG + 네이티브 텍스트박스/콜아웃) 동시 생성",
    )
    footnote: str | None = Field(default=None, description="하단 각주")


# ============================================================
# 8. PPTX 조립 (PPTX)
# ============================================================
class SlideItem(BaseModel):
    """PPTX 개별 슬라이드 구성 명세."""

    title: str = Field(..., description="슬라이드 제목")
    subtitle: str | None = Field(default=None, description="슬라이드 부제/핵심 메시지")
    layout: Literal[
        "single",
        "two_column",
        "grid_2x2",
        "title_only",
        "native_table",
        "native_chart",
        "native_infographic",
        "native_schedule",
        "native_diagram",
        "native_three",
        "annotated_image",
        "split_content",
        "image_overlay",
    ] = Field(default="single", description="슬라이드 배치 유형")
    images: list[str] = Field(default_factory=list, description="삽입할 이미지 파일 경로 목록")
    captions: list[str] = Field(default_factory=list, description="각 이미지 하단 캡션")
    table_spec: TableSpec | None = Field(default=None, description="네이티브 표 삽입용 명세")
    chart_spec: ChartSpec | None = Field(default=None, description="네이티브 차트 삽입용 명세")
    infographic_spec: InfographicSpec | None = Field(default=None, description="네이티브 인포그래픽 도형 삽입용 명세")
    schedule_spec: ScheduleSpec | None = Field(default=None, description="네이티브 일정(간트/타임라인/캘린더/로드맵) 삽입용 명세")
    diagram_spec: DiagramSpec | None = Field(default=None, description="네이티브 다이어그램(도형·커넥터·텍스트) 삽입용 명세")
    three_spec: ThreeSpec | None = Field(default=None, description="텍스트 분리형 Three.js 3D 슬라이드 삽입용 명세")
    annotations: list[dict[str, Any]] = Field(
        default_factory=list,
        description="annotated_image용 네이티브 주석(rect/arrow/callout) 목록",
    )
    overlay: TextOverlaySpec | None = Field(
        default=None, description="image_overlay용 편집 가능 텍스트 오버레이 명세"
    )
    right_title: str | None = Field(default=None, description="split_content 우측 영역 소제목")
    bullets: list[str] = Field(
        default_factory=list, description="split_content / title_only 편집 가능 불릿 목록"
    )
    attribution: str | None = Field(default=None, description="슬라이드 하단 출처 문구")
    notes: str | None = Field(default=None, description="발표자 노트(manifest 요약 등)")


class PptxSpec(BaseModel):
    """PPTX 프레젠테이션 조립 명세."""

    title: str = Field(..., description="프레젠테이션 제목")
    subtitle: str | None = Field(default=None, description="표지 부제(작성일/부서 등)")
    cover_image: str | None = Field(
        default=None, description="표지 배경 이미지 경로(제목·부제는 편집 가능한 네이티브 텍스트로 배치)"
    )
    cover_overlay_opacity: float = Field(
        default=0.52, ge=0.0, le=0.95, description="표지 배경 위 반투명 스크림 불투명도"
    )
    template_path: str | None = Field(default=None, description="사내 마스터 PPTX 경로(선택)")
    slides: list[SlideItem] = Field(..., min_length=1, description="본문 슬라이드 목록")


# ============================================================
# 9. 주간 컴플라이언스 보고서 패키지 프리셋
# ============================================================
class WeeklyReportSpec(BaseModel):
    """주간 컴플라이언스 보고서 5종 일괄 생성 + PPTX 조립 명세."""

    report_title: str = Field(..., description="보고서 제목(예: '2026년 12월 2주차 컴플라이언스 주간 보고')")
    department: str = Field(default="컴플라이언스팀", description="작성 부서")
    report_date: str = Field(..., description="보고 기준일 (YYYY-MM-DD)")
    kpi_items: list[InfographicItem] = Field(..., min_length=1, description="① 금주 요약 KPI 카드")
    status_rows: list[dict[str, Any]] = Field(..., description="② 점검 현황표(RAG) 행 목록")
    issue_rows: list[dict[str, Any]] = Field(..., description="③ 이슈/조치 목록 행 목록")
    next_week_tasks: list[ScheduleTask] = Field(..., description="④ 차주 일정 간트 작업 목록")
    regulatory_events: list[TimelineEvent] = Field(..., description="⑤ 규제 동향 타임라인 이벤트")
    build_pptx: bool = Field(default=True, description="5종 산출물을 PPTX로 자동 조립할지 여부")
    editable_pptx: bool = Field(
        default=True,
        description="True이면 PPTX 슬라이드를 편집 가능한 네이티브 도형·표로 생성, False이면 PNG 이미지 삽입",
    )
    template_path: str | None = Field(default=None, description="사내 PPTX 템플릿 경로(선택)")
