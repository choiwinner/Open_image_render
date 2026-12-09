"""외부 .glb 모델 스튜디오 목업 렌더러(product_mockup)."""

from __future__ import annotations

import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scene_lighting import (  # noqa: E402
    configure_render,
    make_principled_material,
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

    model_path = params.get("model_path", "")
    if model_path and Path(model_path).exists():
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(model_path))
        imported = [obj for obj in bpy.data.objects if obj not in before]
        normalize_objects(imported, target_size=2.0)
    else:
        # 모델 경로가 없으면 기본 스튜디오 더미 박스 생성
        bpy.ops.mesh.primitive_cube_add(size=1.4, location=(0, 0, 0.7))
        obj = bpy.context.active_object
        obj.data.materials.append(make_principled_material("DummyProduct", "#2E86AB", 0.3, 0.25))

    setup_isometric_camera(target=(0.0, 0.0, 0.9), ortho_scale=3.4)
    if out_path:
        configure_render(out_path, **render_cfg)
        bpy.ops.render.render(write_still=True)
