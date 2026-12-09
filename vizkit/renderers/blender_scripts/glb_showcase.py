"""TRELLIS .glb 또는 사용자 .glb/.obj/.fbx 쇼케이스 렌더러(glb_showcase)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scene_lighting import (  # noqa: E402
    configure_render,
    normalize_objects,
    parse_cli_args,
    reset_scene,
    setup_isometric_camera,
    setup_studio_lighting,
)

if __name__ == "__main__":
    params, out_path, render_cfg = parse_cli_args()
    reset_scene()
    setup_studio_lighting(hdri_path=params.get("hdri_path"))

    model_path = Path(params.get("model_path", ""))
    if not model_path.exists():
        raise FileNotFoundError(f"3D 모델 파일을 찾을 수 없습니다: {model_path}")

    ext = model_path.suffix.lower()
    before = set(bpy.data.objects)
    if ext in {".glb", ".gltf"}:
        bpy.ops.import_scene.gltf(filepath=str(model_path))
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(model_path))
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(model_path))
    else:
        raise ValueError(f"지원하지 않는 3D 모델 형식입니다: {ext}")

    imported = [obj for obj in bpy.data.objects if obj not in before]
    normalize_objects(imported, target_size=2.1)

    yaw_deg = float(params.get("yaw_deg", 0.0))
    if yaw_deg != 0.0:
        root = bpy.data.objects.get("VizkitRoot")
        if root:
            root.rotation_euler = (0, 0, math.radians(yaw_deg))

    setup_isometric_camera(target=(0.0, 0.0, 0.9), ortho_scale=3.3)
    if out_path:
        configure_render(out_path, **render_cfg)
        bpy.ops.render.render(write_still=True)
