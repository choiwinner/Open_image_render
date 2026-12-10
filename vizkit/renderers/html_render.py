"""Jinja2 HTML 템플릿 + Playwright Chromium 스크린샷 렌더러(오버플로 자동 복구 포함)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.sync_api import sync_playwright

from vizkit.theme.icons.catalog import get_icon_svg
from vizkit.theme.loader import Theme

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


@dataclass
class OverflowReport:
    """HTML 렌더링 시 텍스트 오버플로 점검 및 축소 재시도 결과."""

    overflow_detected: bool = False
    resolved: bool = True
    final_scale: float = 1.0
    attempts: int = 1
    elements: list[str] = field(default_factory=list)


def get_jinja_env() -> Environment:
    """vizkit 공용 Jinja2 환경을 생성한다."""
    env = Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals["icon_svg"] = get_icon_svg
    return env


WEBGL_CHROMIUM_ARGS: list[str] = [
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
]


def _launch_chromium(playwright_ctx: Any, enable_webgl: bool = False) -> Any:
    """Playwright Chromium 실행(실패 시 시스템 Edge/Chrome 채널 폴백, WebGL 플래그 선택)."""
    launch_kwargs: dict[str, Any] = {"headless": True}
    if enable_webgl:
        launch_kwargs["args"] = list(WEBGL_CHROMIUM_ARGS)

    try:
        return playwright_ctx.chromium.launch(**launch_kwargs)
    except Exception as primary_err:
        for channel in ("msedge", "chrome"):
            try:
                return playwright_ctx.chromium.launch(channel=channel, **launch_kwargs)
            except Exception:
                continue
        raise RuntimeError(
            "Playwright Chromium을 실행할 수 없습니다. "
            "`uv run playwright install chromium`을 실행해 주세요."
        ) from primary_err


def probe_playwright_webgl() -> dict[str, Any]:
    """헤드리스 Chromium/Edge에서 WebGL(Three.js) 컨텍스트 생성 가능 여부를 점검한다."""
    try:
        with sync_playwright() as p:
            browser = _launch_chromium(p, enable_webgl=True)
            try:
                page = browser.new_page()
                info = page.evaluate(
                    """() => {
                        const c = document.createElement('canvas');
                        const gl = c.getContext('webgl2') || c.getContext('webgl');
                        if (!gl) return {available: false, renderer: null};
                        const dbg = gl.getExtension('WEBGL_debug_renderer_info');
                        const renderer = dbg ? gl.getParameter(dbg.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
                        return {available: true, renderer: String(renderer || 'webgl')};
                    }"""
                )
                return dict(info)
            finally:
                browser.close()
    except Exception as exc:
        return {"available": False, "renderer": None, "error": str(exc)[:160]}


OVERFLOW_CHECK_JS = """
() => {
  const issues = [];
  const nodes = document.querySelectorAll('td, th, .card, .kpi-value, .kpi-title, .gantt-label, .badge, h1, h2, h3, p, span');
  for (const el of nodes) {
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    const hDiff = el.scrollWidth - el.clientWidth;
    if (el.clientWidth > 0 && hDiff > 3) {
      const txt = (el.innerText || '').trim().slice(0, 32);
      issues.push(`${el.tagName.toLowerCase()}("${txt}") +${Math.round(hDiff)}px`);
    }
  }
  return issues.slice(0, 10);
}
"""


def render_html_to_png(
    html_content: str,
    output_path: Path,
    width: int = 1280,
    height: int | None = None,
    device_scale_factor: float = 2.0,
    transparent: bool = False,
    selector: str = "#viz-root",
    check_overflow: bool = True,
    html_builder: Any = None,
) -> OverflowReport:
    """HTML 문자열을 Playwright로 PNG 스크린샷 렌더링한다.

    html_builder(font_scale: float) 콜백을 넘기면 오버플로 탐지 시
    폰트 축소(0.92 → 0.84 → 0.76)를 최대 3회 자동 재시도한다.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    report = OverflowReport()
    scales = [1.0, 0.92, 0.84, 0.76] if (check_overflow and html_builder is not None) else [1.0]

    with sync_playwright() as p:
        browser = _launch_chromium(p)
        try:
            viewport_h = height if height is not None else 900
            context = browser.new_context(
                viewport={"width": width, "height": viewport_h},
                device_scale_factor=device_scale_factor,
            )
            page = context.new_page()

            for idx, scale in enumerate(scales, start=1):
                current_html = html_builder(scale) if html_builder is not None else html_content
                page.set_content(current_html, wait_until="load")
                page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")

                report.attempts = idx
                report.final_scale = scale

                if check_overflow:
                    issues = page.evaluate(OVERFLOW_CHECK_JS)
                    if issues:
                        report.overflow_detected = True
                        report.elements = list(issues)
                        report.resolved = False
                        if idx < len(scales):
                            continue
                    else:
                        report.resolved = True
                        report.elements = []
                        break
                else:
                    break

            target = page.locator(selector).first
            if target.count() > 0:
                target.screenshot(
                    path=str(output_path),
                    omit_background=transparent,
                )
            else:
                page.screenshot(
                    path=str(output_path),
                    full_page=(height is None),
                    omit_background=transparent,
                )
        finally:
            browser.close()

    return report


def render_template_to_png(
    template_name: str,
    context: dict[str, Any],
    theme: Theme,
    output_path: Path,
    width: int = 1280,
    height: int | None = None,
    device_scale_factor: float = 2.0,
    transparent: bool = False,
    check_overflow: bool = True,
) -> OverflowReport:
    """Jinja2 템플릿과 테마를 결합해 PNG로 렌더링한다."""
    env = get_jinja_env()
    template = env.get_template(template_name)

    def _build(scale: float) -> str:
        full_ctx = {
            **context,
            "theme": theme,
            "theme_css": theme.css_variables(font_scale=scale),
            "transparent": transparent,
            "canvas_width": width,
        }
        return template.render(**full_ctx)

    return render_html_to_png(
        html_content=_build(1.0),
        output_path=output_path,
        width=width,
        height=height,
        device_scale_factor=device_scale_factor,
        transparent=transparent,
        check_overflow=check_overflow,
        html_builder=_build,
    )
