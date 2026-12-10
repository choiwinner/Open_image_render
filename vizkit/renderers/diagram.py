"""다이어그램(Diagram) 렌더러: Mermaid(mmdc 또는 Playwright 내장 폴백) / Graphviz / D2."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from vizkit.config import Settings, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.renderers.html_render import (
    TEMPLATES_DIR,
    _launch_chromium,
    get_jinja_env,
    render_template_to_png,
)
from vizkit.schemas.specs import DiagramSpec
from vizkit.theme.loader import Theme, load_theme

# 컴플라이언스·보고서 기본 Mermaid 프리셋
DIAGRAM_PRESETS: dict[str, str] = {
    "approval_flow": """flowchart LR
    A["기안 부서<br/>점검·요청서 작성"] --> B["실무 검토<br/>컴플라이언스 담당"]
    B --> C{"법규 적합성<br/>충족 여부"}
    C -->|"적합"| D["팀장 승인"]
    C -->|"보완 필요"| A
    D --> E["준법감시인 최종 결재"]
    E --> F["이행 및 증빙 보관"]
""",
    "internal_control": """flowchart TD
    P["1. 정책·규정 수립"] --> M["2. 상시 모니터링"]
    M --> D{"이상 징후<br/>탐지"}
    D -->|"정상"| R["정기 보고"]
    D -->|"이슈 발생"| I["3. 원인 조사 및 시정조치"]
    I --> V["4. 이행 점검 및 재발방지"]
    V --> R
""",
    "org_chart": """flowchart TD
    CEO["대표이사 / 이사회"] --> CCO["준법감시인 (CCO)"]
    CCO --> T1["규제대응팀"]
    CCO --> T2["내부통제점검팀"]
    CCO --> T3["정보보호·개인정보팀"]
    T1 --> T1A["법령 모니터링"]
    T2 --> T2A["정기·수시 감사"]
    T3 --> T3A["접근통제·보안점검"]
""",
    "raci": """flowchart LR
    subgraph 단계["컴플라이언스 점검 RACI 역할"]
      S1["계획 수립<br/>R: 점검팀 / A: CCO"] --> S2["현장 점검<br/>R: 점검팀 / C: 현업"]
      S2 --> S3["개선 조치<br/>R: 현업 / A: 본부장 / I: CCO"]
      S3 --> S4["이행 확인<br/>R: 점검팀 / A: CCO"]
    end
""",
}

MERMAID_BUNDLE_JS = TEMPLATES_DIR / "assets" / "mermaid.min.js"


def resolve_diagram_source(spec: DiagramSpec) -> str:
    """소스 문자열, 외부 파일, 프리셋 순으로 다이어그램 소스를 확정한다."""
    if spec.source_file:
        return Path(spec.source_file).read_text(encoding="utf-8")
    if spec.source.strip():
        return spec.source
    if spec.preset != "custom" and spec.preset in DIAGRAM_PRESETS:
        return DIAGRAM_PRESETS[spec.preset]
    raise ValueError("다이어그램 소스(source), source_file 또는 preset을 지정해야 합니다.")


def _render_mermaid_via_mmdc(
    mmdc_exe: str,
    source: str,
    theme: Theme,
    width: int,
) -> str:
    """mmdc CLI를 사용해 SVG 문자열을 생성한다."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        src_file = tmp_dir / "diagram.mmd"
        cfg_file = tmp_dir / "mermaid-config.json"
        svg_file = tmp_dir / "diagram.svg"

        src_file.write_text(source, encoding="utf-8")
        cfg_payload = {
            "theme": "base",
            "themeVariables": {
                "fontFamily": f"{theme.font.family}, Noto Sans KR, Malgun Gothic, sans-serif",
                "primaryColor": theme.colors.primary_light,
                "primaryTextColor": theme.colors.primary,
                "primaryBorderColor": theme.colors.primary,
                "lineColor": theme.colors.accent,
            },
        }
        cfg_file.write_text(json.dumps(cfg_payload, ensure_ascii=False), encoding="utf-8")

        proc = subprocess.run(
            [mmdc_exe, "-i", str(src_file), "-o", str(svg_file), "-c", str(cfg_file), "-w", str(width)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if proc.returncode != 0 or not svg_file.exists():
            err = (proc.stderr or proc.stdout).strip()
            raise RuntimeError(f"Mermaid 문법/렌더링 오류(mmdc): {err}")
        return svg_file.read_text(encoding="utf-8")


def _render_mermaid_via_playwright(
    spec: DiagramSpec,
    source: str,
    theme: Theme,
    output_path: Path,
) -> Path:
    """Playwright 내장 브라우저로 Mermaid를 직접 렌더링해 PNG로 저장한다."""
    env = get_jinja_env()
    template = env.get_template("diagram.html")
    mermaid_js_inline = (
        MERMAID_BUNDLE_JS.read_text(encoding="utf-8") if MERMAID_BUNDLE_JS.exists() else None
    )

    html = template.render(
        title=spec.title,
        subtitle=spec.subtitle,
        footnote=spec.footnote,
        theme=theme,
        theme_css=theme.css_variables(font_scale=1.0),
        transparent=spec.transparent,
        canvas_width=spec.width,
        pre_rendered_svg=None,
        mermaid_js_inline=mermaid_js_inline,
        mermaid_source_json=json.dumps(source, ensure_ascii=False),
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = _launch_chromium(p)
        try:
            ctx = browser.new_context(
                viewport={"width": spec.width, "height": 900},
                device_scale_factor=2.0,
            )
            page = ctx.new_page()
            page.set_content(html, wait_until="networkidle" if not mermaid_js_inline else "load")
            page.wait_for_function("() => window.__MERMAID_DONE__ === true", timeout=20000)
            err_msg = page.evaluate("() => window.__MERMAID_ERROR__")
            if err_msg:
                raise RuntimeError(f"Mermaid 문법/렌더링 오류: {err_msg}")
            page.locator("#viz-root").screenshot(
                path=str(output_path),
                omit_background=spec.transparent,
            )
        finally:
            browser.close()
    return output_path


def _render_cli_svg(exe: str, args: list[str], source: str, suffix: str) -> str:
    """Graphviz(dot) 또는 D2 CLI로 SVG를 생성한다."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        in_file = tmp_dir / f"input{suffix}"
        out_file = tmp_dir / "output.svg"
        in_file.write_text(source, encoding="utf-8")

        cmd = [exe] + [a.replace("{in}", str(in_file)).replace("{out}", str(out_file)) for a in args]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
        if proc.returncode != 0 or not out_file.exists():
            err = (proc.stderr or proc.stdout).strip()
            raise RuntimeError(f"다이어그램 문법/실행 오류({Path(exe).name}): {err}")
        return out_file.read_text(encoding="utf-8")


def render_diagram(
    spec: DiagramSpec,
    theme: Theme | None = None,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> tuple[Path, str]:
    """DiagramSpec을 PNG로 렌더링하고 (파일 경로, 사용된 렌더러 이름)을 반환한다."""
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)
    source = resolve_diagram_source(spec)
    out_path = allocate_output_path(
        f"diagram_{spec.engine}_{spec.title}",
        "png",
        output_dir=output_dir,
        settings=cfg,
    )

    if spec.engine == "mermaid":
        mmdc = cfg.diagram.mmdc_path or shutil.which("mmdc")
        if mmdc:
            svg_str = _render_mermaid_via_mmdc(mmdc, source, th, spec.width)
            render_template_to_png(
                template_name="diagram.html",
                context={
                    "title": spec.title,
                    "subtitle": spec.subtitle,
                    "footnote": spec.footnote,
                    "pre_rendered_svg": svg_str,
                },
                theme=th,
                output_path=out_path,
                width=spec.width,
                transparent=spec.transparent,
                check_overflow=False,
            )
            return out_path, "mermaid-mmdc"

        _render_mermaid_via_playwright(spec, source, th, out_path)
        return out_path, "mermaid-playwright"

    if spec.engine == "graphviz":
        dot = cfg.diagram.dot_path or shutil.which("dot")
        if not dot:
            raise RuntimeError(
                "Graphviz(`dot`)가 설치되어 있지 않습니다. "
                "Graphviz를 설치하거나 `--engine mermaid`를 대안으로 사용해 주세요."
            )
        svg_str = _render_cli_svg(dot, ["-Tsvg", "{in}", "-o", "{out}"], source, ".dot")
        render_template_to_png(
            template_name="diagram.html",
            context={
                "title": spec.title,
                "subtitle": spec.subtitle,
                "footnote": spec.footnote,
                "pre_rendered_svg": svg_str,
            },
            theme=th,
            output_path=out_path,
            width=spec.width,
            transparent=spec.transparent,
            check_overflow=False,
        )
        return out_path, "graphviz-dot"

    if spec.engine == "d2":
        d2_exe = cfg.diagram.d2_path or shutil.which("d2")
        if not d2_exe:
            raise RuntimeError(
                "D2(`d2`)가 설치되어 있지 않습니다. "
                "D2를 설치하거나 `--engine mermaid`를 대안으로 사용해 주세요."
            )
        svg_str = _render_cli_svg(d2_exe, ["{in}", "{out}"], source, ".d2")
        render_template_to_png(
            template_name="diagram.html",
            context={
                "title": spec.title,
                "subtitle": spec.subtitle,
                "footnote": spec.footnote,
                "pre_rendered_svg": svg_str,
            },
            theme=th,
            output_path=out_path,
            width=spec.width,
            transparent=spec.transparent,
            check_overflow=False,
        )
        return out_path, "d2"

    raise ValueError(f"지원하지 않는 다이어그램 엔진입니다: {spec.engine}")


DIAGRAM_LAYOUT_EXTRACT_JS = """
() => {
  const svg = document.querySelector('#diagram-stage svg');
  if (!svg) return { width: 1, height: 1, clusters: [], nodes: [], edges: [], edge_labels: [] };

  const svgRect = svg.getBoundingClientRect();
  const sw = Math.max(svgRect.width, 1);
  const sh = Math.max(svgRect.height, 1);

  const normBox = (r) => ({
    x: Number(((r.left - svgRect.left) / sw).toFixed(4)),
    y: Number(((r.top - svgRect.top) / sh).toFixed(4)),
    w: Number((r.width / sw).toFixed(4)),
    h: Number((r.height / sh).toFixed(4)),
  });

  const cleanText = (el) => {
    if (!el) return '';
    const clone = el.cloneNode(true);
    clone.querySelectorAll('br').forEach(br => br.replaceWith('\\n'));
    return (clone.textContent || '')
      .split('\\n')
      .map(s => s.replace(/\\s+/g, ' ').trim())
      .filter(Boolean)
      .join('\\n');
  };

  const toHex = (cssColor) => {
    if (!cssColor || cssColor === 'none' || cssColor === 'transparent') return null;
    if (cssColor.startsWith('#')) return cssColor;
    const m = cssColor.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/);
    if (!m) return null;
    const h = (n) => Number(n).toString(16).padStart(2, '0');
    return '#' + h(m[1]) + h(m[2]) + h(m[3]);
  };

  // 1. 서브그래프 클러스터 추출
  const clusters = [];
  svg.querySelectorAll('g.cluster').forEach((g) => {
    const shapeEl = g.querySelector('rect, polygon');
    if (!shapeEl) return;
    const r = shapeEl.getBoundingClientRect();
    if (r.width < 10 || r.height < 10) return;
    const labelEl = g.querySelector('.cluster-label, text');
    const st = window.getComputedStyle(shapeEl);
    clusters.push({
      title: cleanText(labelEl),
      ...normBox(r),
      fill: toHex(st.fill),
      stroke: toHex(st.stroke),
    });
  });

  // 2. 노드 추출 (Mermaid flowchart / Graphviz node)
  const nodes = [];
  svg.querySelectorAll('g.node').forEach((g, idx) => {
    const shapeEl = g.querySelector('polygon, circle, ellipse, rect, path.basic');
    const targetRect = shapeEl ? shapeEl.getBoundingClientRect() : g.getBoundingClientRect();
    if (targetRect.width < 6 || targetRect.height < 6) return;

    let shape = 'rounded_rect';
    if (shapeEl) {
      const tag = shapeEl.tagName.toLowerCase();
      if (tag === 'polygon') {
        const pts = (shapeEl.getAttribute('points') || '').trim().split(/\\s+/);
        shape = pts.length === 4 ? 'diamond' : 'rect';
      } else if (tag === 'circle' || tag === 'ellipse') {
        shape = 'oval';
      } else if (tag === 'rect') {
        const rx = parseFloat(shapeEl.getAttribute('rx') || '0');
        shape = rx > 1 ? 'rounded_rect' : 'rect';
      }
    }

    const labelEl = g.querySelector('.nodeLabel, foreignObject, text');
    const text = cleanText(labelEl || g);
    const st = shapeEl ? window.getComputedStyle(shapeEl) : null;
    nodes.push({
      id: g.id || `node_${idx + 1}`,
      text,
      shape,
      ...normBox(targetRect),
      fill: st ? toHex(st.fill) : null,
      stroke: st ? toHex(st.stroke) : null,
    });
  });

  // 3. 엣지(화살표 경로) 추출 — ScreenCTM 기반 정확 샘플링 + 단순화
  const simplifyPath = (pts, tol) => {
    if (pts.length <= 2) return pts;
    const out = [pts[0]];
    for (let i = 1; i < pts.length - 1; i++) {
      const prev = out[out.length - 1];
      const curr = pts[i];
      const next = pts[i + 1];
      const dx1 = curr[0] - prev[0], dy1 = curr[1] - prev[1];
      const dx2 = next[0] - curr[0], dy2 = next[1] - curr[1];
      const cross = Math.abs(dx1 * dy2 - dy1 * dx2);
      const len = Math.hypot(dx1, dy1) * Math.hypot(dx2, dy2) + 1e-6;
      if (cross / len > tol) {
        out.push(curr);
      }
    }
    out.push(pts[pts.length - 1]);
    return out;
  };

  const edges = [];
  const edgePaths = svg.querySelectorAll('path.flowchart-link, g.edgePath path, g.edge path');
  edgePaths.forEach((pEl) => {
    if (typeof pEl.getTotalLength !== 'function') return;
    const total = pEl.getTotalLength();
    if (!total || total < 4) return;
    const ctm = pEl.getScreenCTM();
    if (!ctm) return;

    const samples = 12;
    const rawPts = [];
    for (let i = 0; i <= samples; i++) {
      const pt = pEl.getPointAtLength((total * i) / samples);
      const sx = pt.x * ctm.a + pt.y * ctm.c + ctm.e;
      const sy = pt.x * ctm.b + pt.y * ctm.d + ctm.f;
      rawPts.push([
        Number(((sx - svgRect.left) / sw).toFixed(4)),
        Number(((sy - svgRect.top) / sh).toFixed(4)),
      ]);
    }
    const simplified = simplifyPath(rawPts, 0.08);
    const st = window.getComputedStyle(pEl);
    const hasArrow = Boolean(
      pEl.getAttribute('marker-end') ||
      (pEl.className && String(pEl.className.baseVal || '').includes('flowchart-link'))
    );
    edges.push({
      points: simplified,
      stroke: toHex(st.stroke),
      dashed: Boolean(st.strokeDasharray && st.strokeDasharray !== 'none'),
      arrow_end: hasArrow,
    });
  });

  // 4. 엣지 라벨 추출
  const edge_labels = [];
  svg.querySelectorAll('g.edgeLabel').forEach((g) => {
    const text = cleanText(g);
    if (!text) return;
    const r = g.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return;
    edge_labels.push({
      text,
      ...normBox(r),
    });
  });

  return {
    width: Math.round(sw),
    height: Math.round(sh),
    aspect: Number((sw / sh).toFixed(4)),
    clusters,
    nodes,
    edges,
    edge_labels,
  };
}
"""


def extract_diagram_layout(
    spec: DiagramSpec,
    theme: Theme | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """다이어그램을 브라우저 SVG로 배치한 뒤 네이티브 PPTX 도형 변환용 노드·클러스터·엣지 좌표를 추출한다."""
    cfg = settings or load_settings()
    th = theme or load_theme(settings=cfg)
    source = resolve_diagram_source(spec)

    pre_rendered_svg: str | None = None
    if spec.engine == "graphviz":
        dot = cfg.diagram.dot_path or shutil.which("dot")
        if not dot:
            raise RuntimeError("Graphviz(`dot`)가 설치되어 있지 않습니다.")
        pre_rendered_svg = _render_cli_svg(dot, ["-Tsvg", "{in}", "-o", "{out}"], source, ".dot")
    elif spec.engine == "d2":
        d2_exe = cfg.diagram.d2_path or shutil.which("d2")
        if not d2_exe:
            raise RuntimeError("D2(`d2`)가 설치되어 있지 않습니다.")
        pre_rendered_svg = _render_cli_svg(d2_exe, ["{in}", "{out}"], source, ".d2")

    env = get_jinja_env()
    template = env.get_template("diagram.html")
    mermaid_js_inline = (
        MERMAID_BUNDLE_JS.read_text(encoding="utf-8") if MERMAID_BUNDLE_JS.exists() else None
    )

    html = template.render(
        title=spec.title,
        subtitle=spec.subtitle,
        footnote=spec.footnote,
        theme=th,
        theme_css=th.css_variables(font_scale=1.0),
        transparent=spec.transparent,
        canvas_width=spec.width,
        pre_rendered_svg=pre_rendered_svg,
        mermaid_js_inline=mermaid_js_inline,
        mermaid_source_json=json.dumps(source, ensure_ascii=False),
    )

    with sync_playwright() as p:
        browser = _launch_chromium(p)
        try:
            ctx = browser.new_context(viewport={"width": spec.width, "height": 900}, device_scale_factor=1.0)
            page = ctx.new_page()
            wait_mode = "load" if (pre_rendered_svg or mermaid_js_inline) else "networkidle"
            page.set_content(html, wait_until=wait_mode)
            if not pre_rendered_svg:
                page.wait_for_function("() => window.__MERMAID_DONE__ === true", timeout=20000)
                err_msg = page.evaluate("() => window.__MERMAID_ERROR__")
                if err_msg:
                    raise RuntimeError(f"Mermaid 문법/렌더링 오류: {err_msg}")
            layout = page.evaluate(DIAGRAM_LAYOUT_EXTRACT_JS)
            return dict(layout)
        finally:
            browser.close()
