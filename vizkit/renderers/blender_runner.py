"""Blender 3D 템플릿 헤드리스 실행기 및 Blender MCP용 코드 생성기."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from vizkit.config import Settings, find_blender_executable, load_settings
from vizkit.manifest import allocate_output_path
from vizkit.schemas.specs import BlenderSpec

BLENDER_SCRIPTS_DIR = Path(__file__).resolve().parent / "blender_scripts"

BLENDER_TEMPLATES: dict[str, str] = {
    "iso_icon": "아이소메트릭 3D 보고서 아이콘 (shield/lock/document/scale/server)",
    "kpi_bars_3d": "표지·요약용 3D 막대 그래프",
    "product_mockup": "외부 .glb 모델 스튜디오 목업",
    "scene_lighting": "3점 스튜디오 조명 / Poly Haven HDRI 테스트 씬",
    "svg_extrude": "사용자 로고·아이콘 SVG 돌출 입체화 (GPU 불필요)",
    "glb_showcase": "TRELLIS/사용자 .glb·.obj·.fbx 쇼케이스 렌더",
    "depth_relief": "사용자 이미지 + 깊이맵 2.5D 부조",
    "screen_mockup": "사용자 스크린샷 3D 모니터 프레임 매핑",
}


def list_blender_templates() -> list[dict[str, str]]:
    """사용 가능한 Blender 검증 스크립트 템플릿 목록을 반환한다."""
    return [{"name": k, "description": v} for k, v in BLENDER_TEMPLATES.items()]


def build_mcp_code(spec: BlenderSpec, output_path: Path, settings: Settings | None = None) -> str:
    """Blender MCP(`execute_blender_code`)로 바로 전송할 수 있는 자체 실행 bpy 코드를 생성한다."""
    cfg = settings or load_settings()
    script_path = BLENDER_SCRIPTS_DIR / f"{spec.template}.py"
    if not script_path.exists():
        raise FileNotFoundError(f"Blender 템플릿을 찾을 수 없습니다: {spec.template}")

    render_cfg = {
        "width": spec.width,
        "height": spec.height,
        "samples": spec.samples,
        "engine": spec.engine or cfg.blender.default_engine,
        "transparent": spec.transparent,
    }
    params = dict(spec.params)
    if cfg.blender.polyhaven_cache_dir and "hdri_path" not in params:
        hdri_dir = cfg.resolve_path(cfg.blender.polyhaven_cache_dir)
        hdrs = sorted(hdri_dir.glob("*.hdr")) + sorted(hdri_dir.glob("*.exr"))
        if hdrs:
            params["hdri_path"] = str(hdrs[0].resolve())

    return (
        "import json, runpy, sys\n"
        f"sys.argv = ['blender', '--', '--params', {json.dumps(json.dumps(params, ensure_ascii=False))}, "
        f"'--output', {json.dumps(str(output_path.resolve()))}, "
        f"'--render', {json.dumps(json.dumps(render_cfg))}]\n"
        f"runpy.run_path({json.dumps(str(script_path.resolve()))}, run_name='__main__')\n"
    )


def render_blender_headless(
    spec: BlenderSpec,
    output_dir: Path | None = None,
    settings: Settings | None = None,
    fallback_to_three: bool = True,
) -> tuple[Path, dict[str, Any]]:
    """`blender -b --factory-startup -P script.py` 헤드리스 모드로 3D PNG를 렌더링한다.

    Blender가 미설치된 환경이고 `fallback_to_three=True`이면 호환 템플릿(iso_icon, kpi_bars_3d,
    svg_extrude, screen_mockup)을 Three.js 경량 3D 엔진으로 자동 폴백 렌더링한다.
    """
    cfg = settings or load_settings()
    blender_exe = find_blender_executable(cfg.blender.executable)
    if not blender_exe:
        if fallback_to_three:
            from vizkit.renderers.threejs import (
                BLENDER_FALLBACK_TEMPLATES,
                THREE_BUNDLE_JS,
                blender_spec_to_three_spec,
                render_three,
            )

            if spec.template in BLENDER_FALLBACK_TEMPLATES and THREE_BUNDLE_JS.exists():
                three_spec = blender_spec_to_three_spec(spec)
                # 투명 단일 3D 오브젝트 렌더를 위해 clean 모드로 호환 출력
                res = render_three(
                    three_spec,
                    output_dir=output_dir,
                    settings=cfg,
                    capture_full_png=False,
                    capture_clean=True,
                )
                assert res.clean_png_path is not None
                return res.clean_png_path, {
                    "blender_executable": None,
                    "fallback_engine": "threejs-webgl",
                    "template": spec.template,
                    "note": "Blender 미감지로 Three.js 경량 3D 엔진으로 자동 폴백 렌더링했습니다.",
                }
        raise RuntimeError(
            "Blender 실행 파일을 찾을 수 없습니다. Blender 4.x+를 설치하거나 "
            "`settings.yaml`의 `blender.executable`에 경로를 지정해 주세요. "
            "대안으로 `vizkit three` 또는 `report-infographic`을 사용할 수 있습니다."
        )

    script_path = BLENDER_SCRIPTS_DIR / f"{spec.template}.py"
    if not script_path.exists():
        raise FileNotFoundError(f"Blender 템플릿을 찾을 수 없습니다: {spec.template}")

    out_path = allocate_output_path(
        f"blender_{spec.template}_{spec.title}",
        "png",
        output_dir=output_dir,
        settings=cfg,
    )

    params = dict(spec.params)
    if cfg.blender.polyhaven_cache_dir and "hdri_path" not in params:
        hdri_dir = cfg.resolve_path(cfg.blender.polyhaven_cache_dir)
        hdrs = sorted(hdri_dir.glob("*.hdr")) + sorted(hdri_dir.glob("*.exr"))
        if hdrs:
            params["hdri_path"] = str(hdrs[0].resolve())

    render_cfg = {
        "width": spec.width,
        "height": spec.height,
        "samples": spec.samples,
        "engine": spec.engine or cfg.blender.default_engine,
        "transparent": spec.transparent,
    }

    with tempfile.TemporaryDirectory() as tmp:
        params_file = Path(tmp) / "params.json"
        params_file.write_text(json.dumps(params, ensure_ascii=False), encoding="utf-8")

        cmd = [
            blender_exe,
            "-b",
            "--factory-startup",
            "-P",
            str(script_path),
            "--",
            "--params",
            str(params_file),
            "--output",
            str(out_path.resolve()),
            "--render",
            json.dumps(render_cfg),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
        if proc.returncode != 0 or not out_path.exists():
            tail = ((proc.stderr or "") + "\n" + (proc.stdout or ""))[-800:].strip()
            raise RuntimeError(f"Blender 헤드리스 렌더링 실패(code={proc.returncode}): {tail}")

    return out_path, {"blender_executable": blender_exe, "template": spec.template, "render": render_cfg}
