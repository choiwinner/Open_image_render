"""Three.js 경량 3D 렌더러: 오프라인 WebGL PNG, 인터랙티브 HTML, PPTX 텍스트 분리 앵커 추출."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.renderers.html_render import (
    TEMPLATES_DIR,
    _launch_chromium,
    get_jinja_env,
)
from vizkit.renderers.three_text_mapper import resolve_three_spec
from vizkit.schemas.specs import BlenderSpec, ThreeBarItem, ThreeSpec
from vizkit.theme.loader import Theme, load_theme

THREE_BUNDLE_JS = TEMPLATES_DIR / "assets" / "three.bundle.min.js"

THREE_TEMPLATES: dict[str, str] = {
    "layered_arch": "3D 계층 아키텍처 다이어그램 (컴플라이언스 3선 방어·보안/시스템 계층)",
    "kpi_bars_3d": "3D KPI 막대 그래프 (수치·축 라벨·목표 평면, PPTX 텍스트 분리 지원)",
    "iso_icon": "3D 아이소메트릭 아이콘 12종 (shield/lock/server/cloud/database/scale/document/search/alert/users/globe/cube_core)",
    "svg_extrude": "SVG 로고·아이콘 3D 베벨 돌출 (Blender 불필요)",
    "screen_mockup": "3D 각도 노트북·모니터 스크린샷 목업",
    "flow_3d": "3D 아이소메트릭 단계·프로세스 흐름도 (발광 곡선 화살표)",
    "concept_scene": "자연어 텍스트 기반 자동 합성 3D 컨셉 일러스트 (중앙 핵심 오브젝트 + 위성 노드)",
}

# Blender 미설치 시 Three.js로 자동 폴백 가능한 호환 템플릿 집합
BLENDER_FALLBACK_TEMPLATES: frozenset[str] = frozenset(
    {"iso_icon", "kpi_bars_3d", "svg_extrude", "screen_mockup"}
)


@dataclass
class ThreeRenderResult:
    """Three.js 렌더링 결과 패키지."""

    spec: ThreeSpec
    png_path: Path | None = None
    clean_png_path: Path | None = None
    html_path: Path | None = None
    anchors: list[dict[str, Any]] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


def list_three_templates() -> list[dict[str, str]]:
    """사용 가능한 Three.js 3D 템플릿 목록을 반환한다."""
    return [{"name": k, "description": v} for k, v in THREE_TEMPLATES.items()]


def _encode_image_data_uri(image_path: Path) -> str:
    if not image_path.exists():
        raise FileNotFoundError(f"스크린샷 이미지를 찾을 수 없습니다: {image_path}")
    ext = image_path.suffix.lower().lstrip(".")
    mime = "jpeg" if ext in {"jpg", "jpeg"} else ("webp" if ext == "webp" else "png")
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:image/{mime};base64,{b64}"


def _build_scene_config(spec: ThreeSpec, theme: Theme, render_mode: str) -> dict[str, Any]:
    """Three.js HTML 템플릿에 주입할 직렬화 가능 씬 구성 딕셔너리를 만든다."""
    cfg: dict[str, Any] = {
        "render_mode": render_mode,
        "template": spec.template,
        "width": spec.width,
        "height": spec.height,
        "camera_preset": spec.camera_preset,
        "primary": theme.colors.primary,
        "accent": theme.colors.accent,
        "surface": theme.colors.surface,
        "palette": theme.colors.palette,
        "layers": [layer.model_dump() for layer in spec.layers],
        "bars": [bar.model_dump() for bar in spec.bars],
        "unit": spec.unit,
        "target_line": spec.target_line,
        "nodes": [node.model_dump() for node in spec.nodes],
        "focal_icon": spec.focal_icon,
        "device": spec.device,
        "params": dict(spec.params),
    }

    if spec.template == "svg_extrude":
        svg_raw = spec.svg_path or spec.params.get("svg_path")
        if not svg_raw:
            raise ValueError("svg_extrude 템플릿에는 `svg_path`가 필요합니다.")
        svg_file = Path(str(svg_raw))
        if not svg_file.exists():
            raise FileNotFoundError(f"SVG 파일을 찾을 수 없습니다: {svg_file}")
        cfg["svg_content"] = svg_file.read_text(encoding="utf-8")

    if spec.template == "screen_mockup":
        img_raw = spec.image_path or spec.params.get("image_path")
        if img_raw:
            cfg["image_data_uri"] = _encode_image_data_uri(Path(str(img_raw)))

    return cfg


def _render_html_doc(spec: ThreeSpec, theme: Theme, render_mode: str) -> str:
    if not THREE_BUNDLE_JS.exists():
        raise FileNotFoundError(
            f"Three.js 오프라인 번들을 찾을 수 없습니다: {THREE_BUNDLE_JS}. "
            "`scripts/prefetch_assets.py`를 실행하거나 번들을 확인해 주세요."
        )
    three_js_inline = THREE_BUNDLE_JS.read_text(encoding="utf-8")
    scene_cfg = _build_scene_config(spec, theme, render_mode=render_mode)

    env = get_jinja_env()
    template = env.get_template("three.html")
    return template.render(
        title=spec.title,
        subtitle=spec.subtitle,
        footnote=spec.footnote,
        theme=theme,
        theme_css=theme.css_variables(font_scale=1.0),
        transparent=spec.transparent or (render_mode == "clean"),
        canvas_width=spec.width,
        canvas_height=spec.height,
        render_mode=render_mode,
        three_js_inline=three_js_inline,
        scene_config_json=json.dumps(scene_cfg, ensure_ascii=False),
    )


def _capture_mode(
    browser: Any,
    html: str,
    width: int,
    height: int,
    output_path: Path,
    transparent: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """지정된 HTML을 WebGL 컨텍스트로 렌더링해 PNG 캡처 및 2D 투영 앵커를 반환한다."""
    ctx = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=2.0,
    )
    try:
        page = ctx.new_page()
        page.set_content(html, wait_until="load")
        page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
        page.wait_for_function("() => window.__THREE_DONE__ === true", timeout=25000)
        err_msg = page.evaluate("() => window.__THREE_ERROR__")
        if err_msg:
            raise RuntimeError(f"Three.js 렌더링 오류: {err_msg}")

        anchors = page.evaluate("() => window.__THREE_ANCHORS__ || []")
        meta = page.evaluate("() => window.__THREE_META__ || {}")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        page.locator("#viz-root").screenshot(
            path=str(output_path),
            omit_background=transparent,
        )
        return list(anchors), dict(meta)
    finally:
        ctx.close()


def render_three(
    spec: ThreeSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
    capture_full_png: bool = True,
    capture_clean: bool = False,
) -> ThreeRenderResult:
    """ThreeSpec을 WebGL PNG(및 선택적 텍스트 분리용 clean PNG · 인터랙티브 HTML)로 렌더링한다."""
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)
    resolved = resolve_three_spec(spec)

    want_clean = capture_clean or resolved.editable_pptx
    result = ThreeRenderResult(spec=resolved)

    with sync_playwright() as p:
        browser = _launch_chromium(p, enable_webgl=True)
        try:
            if capture_full_png:
                png_path = allocate_output_path(
                    f"three_{resolved.template}_{resolved.title}",
                    "png",
                    output_dir=output_dir,
                    settings=cfg,
                )
                full_html = _render_html_doc(resolved, th, render_mode="png")
                anchors, meta = _capture_mode(
                    browser,
                    full_html,
                    resolved.width,
                    resolved.height,
                    png_path,
                    transparent=resolved.transparent,
                )
                result.png_path = png_path
                result.anchors = anchors
                result.meta = meta

            if want_clean:
                clean_path = allocate_output_path(
                    f"three_clean_{resolved.template}_{resolved.title}",
                    "png",
                    output_dir=output_dir,
                    settings=cfg,
                )
                # PPTX 슬라이드 콘텐츠 비율(약 12.2 x 5.55)에 맞춘 순수 3D 캔버스
                clean_w = resolved.width
                clean_h = int(round(resolved.width * 0.50))
                clean_spec = resolved.model_copy(
                    update={"width": clean_w, "height": clean_h, "transparent": True}
                )
                clean_html = _render_html_doc(clean_spec, th, render_mode="clean")
                clean_anchors, clean_meta = _capture_mode(
                    browser,
                    clean_html,
                    clean_w,
                    clean_h,
                    clean_path,
                    transparent=True,
                )
                result.clean_png_path = clean_path
                result.anchors = clean_anchors
                result.meta = {**result.meta, **clean_meta}
        finally:
            browser.close()

    if resolved.export_html:
        html_path = allocate_output_path(
            f"three_interactive_{resolved.template}_{resolved.title}",
            "html",
            output_dir=output_dir,
            settings=cfg,
        )
        interactive_html = _render_html_doc(resolved, th, render_mode="interactive")
        html_path.write_text(interactive_html, encoding="utf-8")
        result.html_path = html_path

    return result


def blender_spec_to_three_spec(spec: BlenderSpec) -> ThreeSpec:
    """호환 가능한 BlenderSpec을 ThreeSpec으로 변환한다(Blender 미설치 시 자동 폴백용)."""
    if spec.template not in BLENDER_FALLBACK_TEMPLATES:
        raise ValueError(f"Three.js 폴백을 지원하지 않는 Blender 템플릿입니다: {spec.template}")

    params = dict(spec.params)
    bars: list[ThreeBarItem] = []
    if spec.template == "kpi_bars_3d":
        vals = params.get("values") or [62, 78, 86, 94]
        labels = params.get("labels") or [f"항목 {i + 1}" for i in range(len(vals))]
        colors = params.get("colors") or []
        for i, v in enumerate(vals):
            bars.append(
                ThreeBarItem(
                    label=str(labels[i] if i < len(labels) else f"#{i + 1}"),
                    value=float(v),
                    color=str(colors[i]) if i < len(colors) else None,
                )
            )

    return ThreeSpec(
        title=spec.title,
        template=spec.template,  # type: ignore[arg-type]
        focal_icon=str(params.get("icon")) if params.get("icon") else None,
        bars=bars,
        svg_path=str(params["svg_path"]) if params.get("svg_path") else None,
        image_path=str(params["image_path"]) if params.get("image_path") else None,
        params=params,
        width=spec.width,
        height=spec.height,
        transparent=spec.transparent,
    )
