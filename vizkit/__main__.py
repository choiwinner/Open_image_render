"""vizkit 통합 CLI 진입점 (`uv run python -m vizkit <명령>`)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import typer
from pydantic import ValidationError

from vizkit.config import detect_environment, load_settings
from vizkit.license_guard import BlockedModelError
from vizkit.manifest import allocate_output_path, format_cli_json, record_manifest
from vizkit.pptx_builder import (
    build_annotated_image_pptx,
    build_mockup_pptx,
    build_overlay_image_pptx,
    build_pptx,
    build_single_chart_pptx,
    build_single_diagram_pptx,
    build_single_infographic_pptx,
    build_single_schedule_pptx,
    build_single_table_pptx,
    build_single_three_pptx,
)
from vizkit.qa import run_qa_pipeline
from vizkit.renderers.ai_image import generate_ai_image
from vizkit.renderers.blender_runner import (
    build_mcp_code,
    list_blender_templates,
    render_blender_headless,
)
from vizkit.renderers.chart import render_chart
from vizkit.renderers.diagram import render_diagram
from vizkit.renderers.image_input.annotate import annotate_image
from vizkit.renderers.image_input.clean import clean_image
from vizkit.renderers.image_input.edit import edit_image_with_ai, segment_object
from vizkit.renderers.image_input.extract import extract_palette, extract_table_from_image
from vizkit.renderers.image_input.inspect import inspect_image
from vizkit.renderers.image_input.mockup import render_device_mockup
from vizkit.renderers.image_input.redact import redact_image
from vizkit.renderers.image_input.to3d import prepare_to3d
from vizkit.renderers.image_input.vectorize import vectorize_image
from vizkit.renderers.image_search import fetch_web_image, search_web_images
from vizkit.renderers.infographic import render_infographic
from vizkit.renderers.library_search import fetch_library_item, index_library, search_library
from vizkit.renderers.postprocess import overlay_text
from vizkit.renderers.schedule import render_schedule
from vizkit.renderers.table import render_table
from vizkit.renderers.three_text_mapper import build_three_spec_from_text
from vizkit.renderers.threejs import list_three_templates, render_three
from vizkit.renderers.weekly_report import render_weekly_compliance_pack
from vizkit.schemas import SCHEMA_REGISTRY, format_validation_error_ko, get_schema_json
from vizkit.schemas.specs import (
    AIImageSpec,
    BlenderSpec,
    ChartSpec,
    DiagramSpec,
    InfographicSpec,
    PptxSpec,
    ScheduleSpec,
    TableSpec,
    TextOverlaySpec,
    ThreeSpec,
    WeeklyReportSpec,
)
from vizkit.theme.icons.catalog import search_icons
from vizkit.theme.loader import list_available_themes, load_theme

# Windows 콘솔 UTF-8 출력 보장
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

app = typer.Typer(
    name="vizkit",
    help="보고서·PPT 비주얼 생성 엔진 (OpenCode + 사내 오픈소스 LLM용)",
    no_args_is_help=True,
)
icons_app = typer.Typer(help="번들 SVG 아이콘 검색")
img_app = typer.Typer(help="사용자 제공 이미지 분석·가공·마스킹·주석·추출·3D 연계")
library_app = typer.Typer(help="사내 승인 이미지 라이브러리(오프라인) 색인·검색")
search_app = typer.Typer(help="상업 이용 가능 웹 이미지 검색(선택 기능)")
aiimg_app = typer.Typer(help="로컬 AI 이미지 생성 및 한글 오버레이 후처리")
blender_app = typer.Typer(help="Blender 3D 템플릿 렌더링(헤드리스 및 MCP 코드 생성)")
three_app = typer.Typer(help="Three.js 경량 3D 렌더링(무설치·텍스트 기반 3D·인터랙티브 HTML·편집 가능 PPTX)")

app.add_typer(icons_app, name="icons")
app.add_typer(img_app, name="img")
app.add_typer(library_app, name="library")
app.add_typer(search_app, name="search")
app.add_typer(aiimg_app, name="aiimg")
app.add_typer(blender_app, name="blender")
app.add_typer(three_app, name="three")


def _load_json_file(spec_path: Path) -> dict[str, Any]:
    if not spec_path.exists():
        raise FileNotFoundError(f"명세(JSON) 파일을 찾을 수 없습니다: {spec_path}")
    return json.loads(spec_path.read_text(encoding="utf-8-sig"))


def _fail(exc: Exception) -> None:
    if isinstance(exc, ValidationError):
        msg = format_validation_error_ko(exc)
    else:
        msg = str(exc)
    typer.echo(format_cli_json(ok=False, error=msg))
    raise typer.Exit(code=1)


# ============================================================
# 공통 유틸 명령: doctor / schema / themes / icons
# ============================================================
@app.command("doctor")
def cmd_doctor(
    no_network: bool = typer.Option(False, "--no-network", help="외부 웹 검색 접속 시험 생략"),
) -> None:
    """GPU, Blender, 폰트, 다이어그램 도구, 사내 라이브러리, 웹 검색 가용성을 점검한다."""
    try:
        cfg = load_settings()
        report = detect_environment(cfg, probe_network=not no_network)
        typer.echo(format_cli_json(ok=True, data=report, warnings=report.get("recommendations", [])))
    except Exception as exc:
        _fail(exc)


@app.command("schema")
def cmd_schema(
    name: str = typer.Argument(
        ...,
        help=f"조회할 스키마 이름 ({', '.join(sorted(SCHEMA_REGISTRY))})",
    ),
) -> None:
    """지정 비주얼 유형의 JSON Schema를 출력한다."""
    try:
        typer.echo(get_schema_json(name))
    except Exception as exc:
        _fail(exc)


@app.command("themes")
def cmd_themes() -> None:
    """사용 가능한 테마 목록을 출력한다."""
    try:
        cfg = load_settings()
        names = list_available_themes(cfg)
        typer.echo(format_cli_json(ok=True, data={"default": cfg.general.default_theme, "themes": names}))
    except Exception as exc:
        _fail(exc)


@icons_app.command("search")
def cmd_icons_search(
    query: str = typer.Argument("", help="검색할 한/영 키워드(예: '보안', '일정', 'shield')"),
    limit: int = typer.Option(8, "--limit", "-n", help="반환할 최대 아이콘 수"),
) -> None:
    """번들 SVG 아이콘을 한/영 키워드로 검색한다."""
    try:
        matches = search_icons(query, limit=limit)
        typer.echo(format_cli_json(ok=True, data={"query": query, "icons": matches}))
    except Exception as exc:
        _fail(exc)


# ============================================================
# 핵심 비주얼 4종 + 인포그래픽 + PPTX + 주간보고 프리셋
# ============================================================
@app.command("table")
def cmd_table(
    spec: Path = typer.Option(..., "--spec", "-s", help="TableSpec JSON 파일 경로"),
    theme: str | None = typer.Option(None, "--theme", "-t", help="테마 이름 또는 YAML 경로"),
    editable: bool = typer.Option(False, "--editable", help="편집 가능한 PPTX 네이티브 표 동시 생성"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o", help="출력 디렉터리 재정의"),
) -> None:
    """표(Table)를 PNG 이미지(및 선택적 편집 가능 PPTX)로 렌더링한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        model = TableSpec.model_validate(_load_json_file(spec))
        if editable:
            model.editable_pptx = True

        files, ov = render_table(model, theme=th, output_dir=output_dir, settings=cfg)
        qa_info, warnings = run_qa_pipeline(
            files[0], overflow_report=ov, expected_texts=[model.title], settings=cfg
        )
        all_files = list(files)
        if model.editable_pptx:
            all_files.append(build_single_table_pptx(model, theme=th, output_dir=output_dir, settings=cfg))

        manifest = record_manifest(
            output_files=all_files,
            item_type="table",
            renderer="html-playwright" + ("+pptx-native" if model.editable_pptx else ""),
            theme=th.name,
            spec_path=spec,
            licenses=["MIT (vizkit)", "SIL OFL-1.1 (fonts)"],
            qa_info=qa_info,
        )
        typer.echo(format_cli_json(ok=True, files=all_files, warnings=warnings, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@app.command("chart")
def cmd_chart(
    spec: Path = typer.Option(..., "--spec", "-s", help="ChartSpec JSON 파일 경로"),
    theme: str | None = typer.Option(None, "--theme", "-t", help="테마 이름 또는 YAML 경로"),
    editable: bool = typer.Option(False, "--editable", help="편집 가능한 PPTX 네이티브 차트 동시 생성"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o", help="출력 디렉터리 재정의"),
) -> None:
    """차트(Chart)를 PNG 이미지(및 선택적 편집 가능 PPTX)로 렌더링한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        model = ChartSpec.model_validate(_load_json_file(spec))
        if editable:
            model.editable_pptx = True

        out_png = render_chart(model, theme=th, output_dir=output_dir, settings=cfg)
        qa_info, warnings = run_qa_pipeline(out_png, expected_texts=[model.title], settings=cfg)
        all_files = [out_png]
        if model.editable_pptx:
            all_files.append(build_single_chart_pptx(model, theme=th, output_dir=output_dir, settings=cfg))

        manifest = record_manifest(
            output_files=all_files,
            item_type="chart",
            renderer=f"chart-{model.engine}",
            theme=th.name,
            spec_path=spec,
            licenses=["PSF/MIT (matplotlib+koreanize-matplotlib)" if model.engine == "matplotlib" else "MIT (plotly+kaleido)"],
            qa_info=qa_info,
        )
        typer.echo(format_cli_json(ok=True, files=all_files, warnings=warnings, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@app.command("schedule")
def cmd_schedule(
    spec: Path = typer.Option(..., "--spec", "-s", help="ScheduleSpec JSON 파일 경로"),
    theme: str | None = typer.Option(None, "--theme", "-t", help="테마 이름 또는 YAML 경로"),
    editable: bool = typer.Option(False, "--editable", help="편집 가능한 PPTX 네이티브 일정 슬라이드 동시 생성"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o", help="출력 디렉터리 재정의"),
) -> None:
    """일정(간트·타임라인·월간 캘린더·로드맵)을 PNG(및 선택적 편집 가능 PPTX)로 렌더링한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        model = ScheduleSpec.model_validate(_load_json_file(spec))
        if editable:
            model.editable_pptx = True
        out_png, ov = render_schedule(model, theme=th, output_dir=output_dir, settings=cfg)
        qa_info, warnings = run_qa_pipeline(
            out_png, overflow_report=ov, expected_texts=[model.title], settings=cfg
        )
        all_files = [out_png]
        if model.editable_pptx:
            all_files.append(build_single_schedule_pptx(model, theme=th, output_dir=output_dir, settings=cfg))
        manifest = record_manifest(
            output_files=all_files,
            item_type=f"schedule_{model.schedule_type}",
            renderer="html-playwright" + ("+pptx-native" if model.editable_pptx else ""),
            theme=th.name,
            spec_path=spec,
            licenses=["MIT (holidays, vizkit)"],
            qa_info=qa_info,
        )
        typer.echo(format_cli_json(ok=True, files=all_files, warnings=warnings, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@app.command("diagram")
def cmd_diagram(
    spec: Path | None = typer.Option(None, "--spec", "-s", help="DiagramSpec JSON 파일 경로"),
    engine: str = typer.Option("mermaid", "--engine", "-e", help="엔진 (mermaid | graphviz | d2)"),
    src: Path | None = typer.Option(None, "--src", help="다이어그램 소스 파일(.mmd/.dot/.d2)"),
    preset: str = typer.Option("custom", "--preset", help="프리셋 (approval_flow|internal_control|org_chart|raci)"),
    title: str = typer.Option("프로세스 다이어그램", "--title", help="--src/--preset 직접 실행 시 제목"),
    theme: str | None = typer.Option(None, "--theme", "-t", help="테마 이름 또는 YAML 경로"),
    editable: bool = typer.Option(False, "--editable", help="편집 가능한 네이티브 PPTX 다이어그램(도형·커넥터·텍스트) 동시 생성"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o", help="출력 디렉터리 재정의"),
) -> None:
    """Mermaid / Graphviz / D2 다이어그램을 PNG(및 선택적 편집 가능 네이티브 PPTX)로 렌더링한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        if spec is not None:
            model = DiagramSpec.model_validate(_load_json_file(spec))
        else:
            model = DiagramSpec(
                title=title,
                engine=engine,  # type: ignore[arg-type]
                preset=preset,  # type: ignore[arg-type]
                source_file=str(src) if src else None,
            )
        if editable:
            model.editable_pptx = True
        out_png, renderer_used = render_diagram(model, theme=th, output_dir=output_dir, settings=cfg)
        qa_info, warnings = run_qa_pipeline(out_png, expected_texts=[model.title], settings=cfg)
        all_files = [out_png]
        if model.editable_pptx:
            all_files.append(build_single_diagram_pptx(model, theme=th, output_dir=output_dir, settings=cfg))
        manifest = record_manifest(
            output_files=all_files,
            item_type="diagram",
            renderer=renderer_used + ("+pptx-native" if model.editable_pptx else ""),
            theme=th.name,
            spec_path=spec,
            licenses=["MIT (mermaid)" if model.engine == "mermaid" else f"{model.engine}"],
            qa_info=qa_info,
        )
        typer.echo(format_cli_json(ok=True, files=all_files, warnings=warnings, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@app.command("infographic")
def cmd_infographic(
    spec: Path = typer.Option(..., "--spec", "-s", help="InfographicSpec JSON 파일 경로"),
    theme: str | None = typer.Option(None, "--theme", "-t", help="테마 이름 또는 YAML 경로"),
    editable: bool = typer.Option(False, "--editable", help="편집 가능한 PPTX 네이티브 인포그래픽 동시 생성"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o", help="출력 디렉터리 재정의"),
) -> None:
    """인포그래픽(KPI 카드·아이콘 컬럼·단계·비교·배너·체크리스트)을 PNG(및 선택적 편집 가능 PPTX)로 렌더링한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        model = InfographicSpec.model_validate(_load_json_file(spec))
        if editable:
            model.editable_pptx = True
        out_png, ov = render_infographic(model, theme=th, output_dir=output_dir, settings=cfg)
        qa_info, warnings = run_qa_pipeline(
            out_png, overflow_report=ov, expected_texts=[model.title], settings=cfg
        )
        all_files = [out_png]
        if model.editable_pptx:
            all_files.append(build_single_infographic_pptx(model, theme=th, output_dir=output_dir, settings=cfg))
        manifest = record_manifest(
            output_files=all_files,
            item_type=f"infographic_{model.layout}",
            renderer="html-playwright" + ("+pptx-native" if model.editable_pptx else ""),
            theme=th.name,
            spec_path=spec,
            licenses=["MIT (vizkit)", "ISC/MIT (bundled icons)"],
            qa_info=qa_info,
        )
        typer.echo(format_cli_json(ok=True, files=all_files, warnings=warnings, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@app.command("pptx")
def cmd_pptx(
    spec: Path = typer.Option(..., "--spec", "-s", help="PptxSpec JSON 파일 경로"),
    theme: str | None = typer.Option(None, "--theme", "-t", help="테마 이름 또는 YAML 경로"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o", help="출력 디렉터리 재정의"),
) -> None:
    """산출물 이미지와 네이티브 표·차트를 16:9 PPTX 슬라이드로 조립한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        model = PptxSpec.model_validate(_load_json_file(spec))
        out_pptx = build_pptx(model, theme=th, output_dir=output_dir, settings=cfg)
        manifest = record_manifest(
            output_files=[out_pptx],
            item_type="pptx",
            renderer="python-pptx",
            theme=th.name,
            spec_path=spec,
            licenses=["MIT (python-pptx)"],
        )
        typer.echo(format_cli_json(ok=True, files=[out_pptx], manifest=manifest))
    except Exception as exc:
        _fail(exc)


@app.command("weekly")
def cmd_weekly(
    spec: Path = typer.Option(..., "--spec", "-s", help="WeeklyReportSpec JSON 파일 경로"),
    theme: str | None = typer.Option(None, "--theme", "-t", help="테마 이름 또는 YAML 경로"),
    editable: bool = typer.Option(
        True,
        "--editable/--image-slides",
        help="PPTX 슬라이드를 편집 가능한 네이티브 도형·표로 생성(기본값) 또는 PNG 이미지 삽입",
    ),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o", help="출력 디렉터리 재정의"),
) -> None:
    """주간 컴플라이언스 보고서 5종 비주얼 + 편집 가능 PPTX 패키지를 일괄 생성한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        model = WeeklyReportSpec.model_validate(_load_json_file(spec))
        model.editable_pptx = editable
        res = render_weekly_compliance_pack(model, theme=th, output_dir=output_dir, settings=cfg)
        all_files: list[Path] = list(res["images"])  # type: ignore[arg-type]
        if res["pptx"] is not None:
            all_files.append(res["pptx"])  # type: ignore[arg-type]
        manifest = record_manifest(
            output_files=all_files,
            item_type="weekly_compliance_pack",
            renderer="vizkit-weekly-native-pptx" if editable else "vizkit-weekly-image-pptx",
            theme=th.name,
            spec_path=spec,
            licenses=["MIT (vizkit, python-pptx, holidays)"],
        )
        typer.echo(format_cli_json(ok=True, files=all_files, manifest=manifest))
    except Exception as exc:
        _fail(exc)


# ============================================================
# 사용자 제공 이미지 파이프라인 (img)
# ============================================================
@img_app.command("inspect")
def cmd_img_inspect(path: Path = typer.Argument(..., help="분석할 사용자 이미지 경로")) -> None:
    """사용자 이미지의 메타·EXIF·민감정보·유형·3D 적합도를 분석한다."""
    try:
        cfg = load_settings()
        info = inspect_image(path, settings=cfg)
        warnings = ["민감정보 또는 얼굴이 감지되어 `vizkit img redact` 실행을 권고합니다."] if info.get("redact_recommended") else []
        typer.echo(format_cli_json(ok=True, data=info, warnings=warnings))
    except Exception as exc:
        _fail(exc)


@img_app.command("clean")
def cmd_img_clean(
    path: Path = typer.Argument(..., help="정리할 이미지 경로"),
    aspect: str | None = typer.Option(None, "--aspect", help="크롭 비율 (16:9 | 4:3 | 1:1 | 3:2)"),
    max_width: int | None = typer.Option(None, "--max-width", help="최대 너비(px)"),
    remove_bg: bool = typer.Option(False, "--remove-bg", help="배경 제거(투명 PNG)"),
    upscale: float | None = typer.Option(None, "--upscale", help="업스케일 배율(예: 2.0)"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """EXIF 제거, 크롭, 리사이즈, 배경 제거, 업스케일을 수행한다."""
    try:
        cfg = load_settings()
        out_path, steps = clean_image(
            path,
            aspect=aspect,  # type: ignore[arg-type]
            max_width=max_width,
            remove_bg=remove_bg,
            upscale=upscale,
            output_dir=output_dir,
            settings=cfg,
        )
        manifest = record_manifest(
            output_files=[out_path],
            item_type="image_clean",
            renderer=",".join(steps),
            sources=[{"source": "user_provided", "path": str(path.resolve())}],
            licenses=["user_provided"],
        )
        typer.echo(format_cli_json(ok=True, files=[out_path], data={"steps": steps}, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@img_app.command("redact")
def cmd_img_redact(
    path: Path = typer.Argument(..., help="마스킹할 이미지 경로"),
    boxes_json: str | None = typer.Option(None, "--boxes", help='수동 마스킹 JSON 예: "[[10,20,200,40]]"'),
    style: str = typer.Option("blur", "--style", help="마스킹 방식 (blur | box)"),
    no_faces: bool = typer.Option(False, "--no-faces", help="얼굴 자동 블러 비활성화"),
    dry_run: bool = typer.Option(False, "--dry-run", help="이미지 수정 없이 탐지 목록만 확인"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """스크린샷·증빙 이미지의 민감정보와 얼굴을 블러 또는 박스로 마스킹한다."""
    try:
        cfg = load_settings()
        manual_boxes = json.loads(boxes_json) if boxes_json else None
        out_path, regions = redact_image(
            path,
            manual_boxes=manual_boxes,
            blur_faces=not no_faces,
            style=style,  # type: ignore[arg-type]
            dry_run=dry_run,
            output_dir=output_dir,
            settings=cfg,
        )
        files = [out_path] if out_path else []
        manifest = None
        if out_path:
            manifest = record_manifest(
                output_files=[out_path],
                item_type="image_redact",
                renderer=f"redact-{style}",
                sources=[{"source": "user_provided", "path": str(path.resolve())}],
                licenses=["user_provided"],
            )
        typer.echo(
            format_cli_json(
                ok=True,
                files=files,
                data={"dry_run": dry_run, "masked_count": len(regions), "regions": regions},
                manifest=manifest,
            )
        )
    except Exception as exc:
        _fail(exc)


@img_app.command("annotate")
def cmd_img_annotate(
    path: Path = typer.Argument(..., help="주석을 달 이미지 경로"),
    spec: Path = typer.Option(..., "--spec", "-s", help="주석 목록 JSON 파일 경로"),
    title: str = typer.Option("스크린샷 주석", "--title", help="편집 가능 PPTX 슬라이드 제목"),
    theme: str | None = typer.Option(None, "--theme", "-t"),
    editable: bool = typer.Option(False, "--editable", help="원본 이미지 + 편집 가능한 네이티브 주석 도형 PPTX 동시 생성"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """이미지에 빨간 박스·화살표·번호 콜아웃 주석을 합성한다(선택적 네이티브 PPTX 동시 생성)."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        raw = _load_json_file(spec)
        items = raw.get("annotations", raw) if isinstance(raw, dict) else raw
        out_path = annotate_image(path, annotations=items, output_dir=output_dir, settings=cfg)
        all_files = [out_path]
        if editable:
            all_files.append(
                build_annotated_image_pptx(
                    path, annotations=items, title=title, theme=th, output_dir=output_dir, settings=cfg
                )
            )
        manifest = record_manifest(
            output_files=all_files,
            item_type="image_annotate",
            renderer="pillow-annotate" + ("+pptx-native" if editable else ""),
            theme=th.name if editable else None,
            spec_path=spec,
            sources=[{"source": "user_provided", "path": str(path.resolve())}],
            licenses=["user_provided"],
        )
        typer.echo(format_cli_json(ok=True, files=all_files, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@img_app.command("extract-palette")
def cmd_img_palette(
    path: Path = typer.Argument(..., help="색상을 추출할 로고/이미지 경로"),
    n_colors: int = typer.Option(5, "--n-colors", "-n", help="추출할 대표 색 개수"),
    save_theme: bool = typer.Option(False, "--save-theme", help="추출 색으로 임시 테마 YAML 저장"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """로고/이미지에서 대표 색상 팔레트와 선택적 커스텀 테마 YAML을 추출한다."""
    try:
        cfg = load_settings()
        res = extract_palette(path, n_colors=n_colors, save_theme_yaml=save_theme, output_dir=output_dir, settings=cfg)
        files = [res["theme_yaml"]] if res.get("theme_yaml") else []
        typer.echo(format_cli_json(ok=True, files=files, data=res))
    except Exception as exc:
        _fail(exc)


@img_app.command("extract-table")
def cmd_img_extract_table(path: Path = typer.Argument(..., help="표 이미지 경로")) -> None:
    """표 사진·캡처에서 TableSpec 호환 JSON 구조를 추출한다."""
    try:
        res = extract_table_from_image(path)
        warnings = [] if res.get("extracted") else [str(res.get("reason", "추출 실패"))]
        typer.echo(format_cli_json(ok=bool(res.get("extracted")), data=res, warnings=warnings))
    except Exception as exc:
        _fail(exc)


@img_app.command("vectorize")
def cmd_img_vectorize(
    path: Path = typer.Argument(..., help="벡터화할 로고·아이콘 이미지 경로"),
    colormode: str = typer.Option("color", "--colormode", help="color | binary"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """래스터 로고/아이콘을 vtracer(MIT)로 SVG 벡터 변환한다."""
    try:
        cfg = load_settings()
        out_svg = vectorize_image(path, colormode=colormode, output_dir=output_dir, settings=cfg)  # type: ignore[arg-type]
        manifest = record_manifest(
            output_files=[out_svg],
            item_type="image_vectorize",
            renderer="vtracer",
            sources=[{"source": "user_provided", "path": str(path.resolve())}],
            licenses=["user_provided", "MIT (vtracer)"],
        )
        typer.echo(format_cli_json(ok=True, files=[out_svg], manifest=manifest))
    except Exception as exc:
        _fail(exc)


@img_app.command("mockup")
def cmd_img_mockup(
    path: Path = typer.Argument(..., help="프레임에 넣을 스크린샷 경로"),
    device: str = typer.Option("laptop", "--device", "-d", help="laptop | monitor | phone | browser"),
    title: str | None = typer.Option(None, "--title"),
    caption: str | None = typer.Option(None, "--caption"),
    transparent: bool = typer.Option(False, "--transparent"),
    theme: str | None = typer.Option(None, "--theme", "-t"),
    editable: bool = typer.Option(False, "--editable", help="텍스트 없는 프레임 + 편집 가능 제목·캡션 PPTX 동시 생성"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """스크린샷을 노트북/모니터/휴대폰/브라우저 프레임 목업으로 합성한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        out_png = render_device_mockup(
            path,
            device=device,  # type: ignore[arg-type]
            title=title,
            caption=caption,
            transparent=transparent,
            theme=th,
            output_dir=output_dir,
            settings=cfg,
        )
        all_files = [out_png]
        if editable:
            clean_frame = render_device_mockup(
                path,
                device=device,  # type: ignore[arg-type]
                title=None,
                caption=None,
                transparent=True,
                theme=th,
                output_dir=output_dir,
                settings=cfg,
            )
            all_files.append(
                build_mockup_pptx(
                    clean_frame, title=title, caption=caption, theme=th, output_dir=output_dir, settings=cfg
                )
            )
        manifest = record_manifest(
            output_files=all_files,
            item_type="image_mockup",
            renderer=f"html-mockup-{device}" + ("+pptx-native" if editable else ""),
            theme=th.name,
            sources=[{"source": "user_provided", "path": str(path.resolve())}],
            licenses=["user_provided"],
        )
        typer.echo(format_cli_json(ok=True, files=all_files, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@img_app.command("edit")
def cmd_img_edit(
    path: Path = typer.Argument(..., help="편집할 이미지 경로"),
    instruction: str = typer.Option(..., "--instruction", "-i", help="편집 지시 문구"),
    model: str | None = typer.Option(None, "--model"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """Qwen-Image-Edit(GPU 필요)으로 이미지를 지시 편집한다."""
    try:
        cfg = load_settings()
        out_png = edit_image_with_ai(path, instruction=instruction, model_id=model, output_dir=output_dir, settings=cfg)
        manifest = record_manifest(
            output_files=[out_png],
            item_type="image_edit",
            renderer="qwen-image-edit",
            sources=[{"source": "user_provided", "path": str(path.resolve())}],
            licenses=["Apache-2.0 (Qwen-Image-Edit)", "user_provided"],
        )
        typer.echo(format_cli_json(ok=True, files=[out_png], manifest=manifest))
    except Exception as exc:
        _fail(exc)


@img_app.command("segment")
def cmd_img_segment(
    path: Path = typer.Argument(..., help="객체 분리할 이미지 경로"),
    box: str | None = typer.Option(None, "--box", help='관심 영역 JSON "[x, y, w, h]"'),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """지정 영역의 객체를 배경에서 분리해 투명 PNG로 저장한다."""
    try:
        cfg = load_settings()
        parsed_box = json.loads(box) if box else None
        out_png, engine_used = segment_object(path, box=parsed_box, output_dir=output_dir, settings=cfg)
        manifest = record_manifest(
            output_files=[out_png],
            item_type="image_segment",
            renderer=engine_used,
            sources=[{"source": "user_provided", "path": str(path.resolve())}],
            licenses=["user_provided"],
        )
        typer.echo(format_cli_json(ok=True, files=[out_png], manifest=manifest))
    except Exception as exc:
        _fail(exc)


@img_app.command("to3d")
def cmd_img_to3d(
    path: Path = typer.Argument(..., help="3D화할 사용자 이미지 경로"),
    mode: str = typer.Option("auto", "--mode", help="auto | svg_extrude | depth_relief | screen_mockup | trellis"),
    render: bool = typer.Option(True, "--render/--prepare-only", help="준비된 자산으로 Blender 헤드리스 렌더까지 수행"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """사용자 이미지를 3D 모델링 경로(SVG 돌출/깊이 부조/모니터/TRELLIS)로 변환 및 렌더한다."""
    try:
        cfg = load_settings()
        prep = prepare_to3d(path, mode=mode, output_dir=output_dir, settings=cfg)  # type: ignore[arg-type]
        files = [Path(p) for p in prep["intermediate_files"]]
        if render:
            b_spec = BlenderSpec(
                template=prep["blender_template"],
                title=path.stem,
                params=prep["blender_params"],
            )
            rendered_png, b_meta = render_blender_headless(b_spec, output_dir=output_dir, settings=cfg)
            files.append(rendered_png)
            prep["blender_render"] = b_meta
        manifest = record_manifest(
            output_files=files,
            item_type="image_to3d",
            renderer=f"to3d-{prep['mode']}",
            sources=[{"source": "user_provided", "path": str(path.resolve())}],
            licenses=["user_provided", "MIT (vtracer)", "GPL (Blender output free)"],
        )
        typer.echo(format_cli_json(ok=True, files=files, data=prep, manifest=manifest))
    except Exception as exc:
        _fail(exc)


# ============================================================
# 사내 라이브러리 & 웹 이미지 검색
# ============================================================
@library_app.command("index")
def cmd_library_index() -> None:
    """library/ 폴더의 사내 승인 이미지를 색인한다."""
    try:
        res = index_library(load_settings())
        typer.echo(format_cli_json(ok=True, data=res))
    except Exception as exc:
        _fail(exc)


@library_app.command("search")
def cmd_library_search(
    query: str = typer.Option("", "--query", "-q", help="검색 키워드"),
    n: int = typer.Option(12, "--n", help="최대 후보 수"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """사내 승인 이미지 라이브러리를 검색하고 콘택트시트 PNG를 생성한다."""
    try:
        res = search_library(query=query, limit=n, output_dir=output_dir, settings=load_settings())
        files = [res["contact_sheet"]] if res.get("contact_sheet") else []
        typer.echo(format_cli_json(ok=True, files=files, data=res))
    except Exception as exc:
        _fail(exc)


@library_app.command("fetch")
def cmd_library_fetch(
    item_id: int = typer.Option(..., "--id", help="선택한 후보 번호"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """선택한 사내 라이브러리 이미지를 outputs/로 복사하고 manifest에 기록한다."""
    try:
        out_path, meta = fetch_library_item(item_id, output_dir=output_dir, settings=load_settings())
        manifest = record_manifest(
            output_files=[out_path],
            item_type="library_image",
            renderer="local-library",
            sources=[meta],
            licenses=[meta.get("license", "internal-approved")],
        )
        typer.echo(format_cli_json(ok=True, files=[out_path], data=meta, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@search_app.command("query")
def cmd_search_query(
    query: str = typer.Option(..., "--query", "-q", help="영문 일반 개념 검색어(기밀어 금지)"),
    n: int = typer.Option(12, "--n", help="최대 후보 수"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """상업 이용 가능 웹 이미지를 검색해 콘택트시트를 만든다."""
    try:
        res = search_web_images(query=query, limit=n, output_dir=output_dir, settings=load_settings())
        typer.echo(
            format_cli_json(
                ok=True,
                files=[res["contact_sheet"]],
                warnings=res.get("warnings", []),
                data={"count": res["count"], "cache_path": res["cache_path"], "items": res["items"]},
            )
        )
    except Exception as exc:
        _fail(exc)


@search_app.command("fetch")
def cmd_search_fetch(
    candidate_id: int = typer.Option(..., "--id", help="콘택트시트에서 선택한 번호"),
    cache: Path = typer.Option(..., "--cache", help=".search_cache.json 경로"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """선택한 웹 이미지 원본을 다운로드하고 출처·라이선스를 manifest에 기록한다."""
    try:
        out_path, meta = fetch_web_image(candidate_id, cache_path=cache, output_dir=output_dir, settings=load_settings())
        manifest = record_manifest(
            output_files=[out_path],
            item_type="web_image",
            renderer=f"web-{meta['source']}",
            sources=[meta],
            licenses=[meta["license"]],
            attribution_text=meta["attribution_text"],
        )
        typer.echo(format_cli_json(ok=True, files=[out_path], data=meta, manifest=manifest))
    except Exception as exc:
        _fail(exc)


# ============================================================
# AI 이미지 & Blender 3D
# ============================================================
@aiimg_app.command("generate")
def cmd_aiimg_generate(
    spec: Path = typer.Option(..., "--spec", "-s", help="AIImageSpec JSON 파일 경로"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """상업 이용 가능 오픈소스 모델(diffusers/ComfyUI)로 AI 이미지를 생성한다."""
    try:
        cfg = load_settings()
        model = AIImageSpec.model_validate(_load_json_file(spec))
        res = generate_ai_image(model, output_dir=output_dir, settings=cfg)
        manifest = record_manifest(
            output_files=res["files"],
            item_type="ai_image",
            renderer=f"ai-{res['backend']}",
            spec_path=spec,
            licenses=[f"Apache-2.0 ({res['model']['name']})"],
            model_info=res["model"],
        )
        typer.echo(format_cli_json(ok=True, files=res["files"], data={"model": res["model"]}, manifest=manifest))
    except (BlockedModelError, Exception) as exc:
        _fail(exc)


@aiimg_app.command("overlay")
def cmd_aiimg_overlay(
    image: Path = typer.Argument(..., help="텍스트를 합성할 이미지 경로"),
    title: str = typer.Option(..., "--title", help="한글 제목 텍스트"),
    subtitle: str | None = typer.Option(None, "--subtitle", help="한글 부제 텍스트"),
    position: str = typer.Option("bottom_left", "--position", help="top | center | bottom | bottom_left"),
    theme: str | None = typer.Option(None, "--theme", "-t"),
    editable: bool = typer.Option(False, "--editable", help="배경 이미지 + 편집 가능 네이티브 제목·부제 PPTX 동시 생성"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """이미지에 Pretendard/한글 TTF 폰트로 제목·부제를 오버레이 합성한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        ov = TextOverlaySpec(title=title, subtitle=subtitle, position=position)  # type: ignore[arg-type]
        out_path = overlay_text(image, ov, output_dir=output_dir, settings=cfg)
        all_files = [out_path]
        if editable:
            all_files.append(
                build_overlay_image_pptx(image, ov, theme=th, output_dir=output_dir, settings=cfg)
            )
        manifest = record_manifest(
            output_files=all_files,
            item_type="text_overlay",
            renderer="pillow-overlay" + ("+pptx-native" if editable else ""),
            theme=th.name if editable else None,
            sources=[{"path": str(image.resolve())}],
        )
        typer.echo(format_cli_json(ok=True, files=all_files, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@blender_app.command("list-templates")
def cmd_blender_templates() -> None:
    """검증된 Blender 3D 스크립트 템플릿 8종을 출력한다."""
    typer.echo(format_cli_json(ok=True, data={"templates": list_blender_templates()}))


@blender_app.command("render")
def cmd_blender_render(
    spec: Path = typer.Option(..., "--spec", "-s", help="BlenderSpec JSON 파일 경로"),
    fallback_three: bool = typer.Option(
        True,
        "--fallback-three/--no-fallback-three",
        help="Blender 미설치 시 호환 템플릿을 Three.js로 자동 폴백 렌더링",
    ),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """Blender 헤드리스 모드로 3D 템플릿을 투명 PNG 렌더링한다(미설치 시 Three.js 자동 폴백)."""
    try:
        cfg = load_settings()
        model = BlenderSpec.model_validate(_load_json_file(spec))
        out_png, meta = render_blender_headless(
            model, output_dir=output_dir, settings=cfg, fallback_to_three=fallback_three
        )
        used_fallback = meta.get("fallback_engine") == "threejs-webgl"
        manifest = record_manifest(
            output_files=[out_png],
            item_type=f"blender_{model.template}",
            renderer="threejs-webgl-fallback" if used_fallback else "blender-headless",
            spec_path=spec,
            licenses=["MIT (three.js)" if used_fallback else "GPL (Blender, rendered output unrestricted)"],
        )
        warnings = [str(meta["note"])] if used_fallback and meta.get("note") else []
        typer.echo(format_cli_json(ok=True, files=[out_png], warnings=warnings, data=meta, manifest=manifest))
    except Exception as exc:
        _fail(exc)


@blender_app.command("mcp-script")
def cmd_blender_mcp_script(
    spec: Path = typer.Option(..., "--spec", "-s", help="BlenderSpec JSON 파일 경로"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """Blender MCP(`execute_blender_code`)로 바로 전송할 bpy 실행 코드를 출력한다."""
    try:
        cfg = load_settings()
        model = BlenderSpec.model_validate(_load_json_file(spec))
        out_png = allocate_output_path(
            f"blender_mcp_{model.template}_{model.title}",
            "png",
            output_dir=output_dir,
            settings=cfg,
        )
        code = build_mcp_code(model, output_path=out_png, settings=cfg)
        typer.echo(format_cli_json(ok=True, data={"output_path": str(out_png), "code": code}))
    except Exception as exc:
        _fail(exc)


# ============================================================
# Three.js 경량 3D & 텍스트 기반 3D 생성 (three)
# ============================================================
@three_app.command("list-templates")
def cmd_three_templates() -> None:
    """사용 가능한 Three.js 경량 3D 템플릿 7종을 출력한다."""
    typer.echo(format_cli_json(ok=True, data={"templates": list_three_templates()}))


@three_app.command("render")
def cmd_three_render(
    spec: Path = typer.Option(..., "--spec", "-s", help="ThreeSpec JSON 파일 경로"),
    theme: str | None = typer.Option(None, "--theme", "-t", help="테마 이름 또는 YAML 경로"),
    editable: bool = typer.Option(False, "--editable", help="순수 3D PNG + 편집 가능 네이티브 텍스트/콜아웃 PPTX 동시 생성"),
    export_html: bool = typer.Option(False, "--html", help="마우스 회전 가능한 단일 인터랙티브 HTML 파일 동시 저장"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """Three.js WebGL 3D 비주얼을 PNG(및 선택적 인터랙티브 HTML·편집 가능 PPTX)로 렌더링한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        model = ThreeSpec.model_validate(_load_json_file(spec))
        if editable:
            model.editable_pptx = True
        if export_html:
            model.export_html = True

        res = render_three(model, theme=th, output_dir=output_dir, settings=cfg, capture_full_png=True, capture_clean=model.editable_pptx)
        assert res.png_path is not None
        qa_info, warnings = run_qa_pipeline(res.png_path, expected_texts=[res.spec.title], settings=cfg)

        all_files: list[Path] = [res.png_path]
        if res.html_path is not None:
            all_files.append(res.html_path)
        if model.editable_pptx:
            pptx_path = build_single_three_pptx(
                res.spec, render_result=res, theme=th, output_dir=output_dir, settings=cfg
            )
            all_files.append(pptx_path)

        manifest = record_manifest(
            output_files=all_files,
            item_type=f"three_{res.spec.template}",
            renderer="threejs-webgl" + ("+pptx-native" if model.editable_pptx else ""),
            theme=th.name,
            spec_path=spec,
            licenses=["MIT (three.js, vizkit)", "SIL OFL-1.1 (fonts)"],
            qa_info=qa_info,
        )
        typer.echo(
            format_cli_json(
                ok=True,
                files=all_files,
                warnings=warnings,
                data={"template": res.spec.template, "anchor_count": len(res.anchors), "html": str(res.html_path) if res.html_path else None},
                manifest=manifest,
            )
        )
    except Exception as exc:
        _fail(exc)


@three_app.command("from-text")
def cmd_three_from_text(
    text: str = typer.Option(..., "--text", help="3D 비주얼로 변환할 자연어 텍스트(한글/영문)"),
    title: str | None = typer.Option(None, "--title", help="제목 재정의(미지정 시 텍스트에서 자동 추출)"),
    subtitle: str | None = typer.Option(None, "--subtitle", help="부제(선택)"),
    template: str = typer.Option(
        "auto",
        "--template",
        help="auto | layered_arch | kpi_bars_3d | iso_icon | flow_3d | concept_scene",
    ),
    camera: str = typer.Option("isometric", "--camera", help="isometric | front_tilt | hero_left | hero_right | top_angled"),
    transparent: bool = typer.Option(False, "--transparent", help="투명 배경 PNG 출력"),
    theme: str | None = typer.Option(None, "--theme", "-t"),
    editable: bool = typer.Option(False, "--editable", help="텍스트 분리형 편집 가능 PPTX 동시 생성"),
    export_html: bool = typer.Option(False, "--html", help="인터랙티브 3D 단일 HTML 동시 저장"),
    output_dir: Path | None = typer.Option(None, "--output-dir", "-o"),
) -> None:
    """자연어 텍스트를 분석해 내용에 맞는 Three.js 3D 이미지(및 인터랙티브 HTML·편집 가능 PPTX)를 자동 생성한다."""
    try:
        cfg = load_settings()
        th = load_theme(theme, settings=cfg)
        model = build_three_spec_from_text(
            text=text,
            title=title,
            subtitle=subtitle,
            template=template,
            transparent=transparent,
            export_html=export_html,
            editable_pptx=editable,
            camera_preset=camera,
        )
        res = render_three(model, theme=th, output_dir=output_dir, settings=cfg, capture_full_png=True, capture_clean=editable)
        assert res.png_path is not None
        qa_info, warnings = run_qa_pipeline(res.png_path, expected_texts=[res.spec.title], settings=cfg)

        all_files: list[Path] = [res.png_path]
        if res.html_path is not None:
            all_files.append(res.html_path)
        if editable:
            pptx_path = build_single_three_pptx(
                res.spec, render_result=res, theme=th, output_dir=output_dir, settings=cfg
            )
            all_files.append(pptx_path)

        manifest = record_manifest(
            output_files=all_files,
            item_type=f"three_text_{res.spec.template}",
            renderer="threejs-text2scene" + ("+pptx-native" if editable else ""),
            theme=th.name,
            licenses=["MIT (three.js, vizkit)", "SIL OFL-1.1 (fonts)"],
            qa_info=qa_info,
        )
        typer.echo(
            format_cli_json(
                ok=True,
                files=all_files,
                warnings=warnings,
                data={
                    "resolved_template": res.spec.template,
                    "title": res.spec.title,
                    "focal_icon": res.spec.focal_icon,
                    "anchor_count": len(res.anchors),
                    "html": str(res.html_path) if res.html_path else None,
                },
                manifest=manifest,
            )
        )
    except Exception as exc:
        _fail(exc)


if __name__ == "__main__":
    app()
