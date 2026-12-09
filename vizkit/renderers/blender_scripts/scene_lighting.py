"""Blender 공용 씬 초기화, 3점 스튜디오 조명, Poly Haven HDRI 로더 및 카메라 유틸리티.

단독 템플릿(`scene_lighting`)으로도 실행 가능하며, 다른 7개 템플릿에서 import하여 재사용한다.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def parse_cli_args() -> tuple[dict, str, dict]:
    """`blender -b -P script.py -- --params <json> --output <png> --render <json>` 인자를 파싱한다."""
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []

    params: dict = {}
    output_path = ""
    render_cfg: dict = {}

    idx = 0
    while idx < len(argv):
        tok = argv[idx]
        if tok == "--params" and idx + 1 < len(argv):
            p = Path(argv[idx + 1])
            params = json.loads(p.read_text(encoding="utf-8")) if p.exists() else json.loads(argv[idx + 1])
            idx += 2
        elif tok == "--output" and idx + 1 < len(argv):
            output_path = argv[idx + 1]
            idx += 2
        elif tok == "--render" and idx + 1 < len(argv):
            render_cfg = json.loads(argv[idx + 1])
            idx += 2
        else:
            idx += 1
    return params, output_path, render_cfg


def hex_to_rgba(hex_color: str) -> tuple[float, float, float, float]:
    """HEX 색상 문자열을 리니어 RGBA 튜플로 변환한다."""
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    # sRGB → Linear 근사
    return (r ** 2.2, g ** 2.2, b ** 2.2, 1.0)


def reset_scene() -> None:
    """기존 오브젝트·메시·재질을 모두 비워 깨끗한 씬을 만든다."""
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_principled_material(
    name: str,
    hex_color: str = "#1F3A5F",
    metallic: float = 0.25,
    roughness: float = 0.3,
) -> bpy.types.Material:
    """Principled BSDF 기반의 깔끔한 보고서용 3D 재질을 생성한다."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = hex_to_rgba(hex_color)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
    return mat


def setup_studio_lighting(hdri_path: str | None = None) -> None:
    """3점 스튜디오 조명(Key / Fill / Rim) 또는 Poly Haven 캐시 HDRI를 설정한다."""
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("StudioWorld")
    world = scene.world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")

    if hdri_path and Path(hdri_path).exists() and bg:
        env_tex = nt.nodes.new("ShaderNodeTexEnvironment")
        env_tex.image = bpy.data.images.load(hdri_path)
        nt.links.new(env_tex.outputs["Color"], bg.inputs["Color"])
        bg.inputs["Strength"].default_value = 1.0
    elif bg:
        bg.inputs["Color"].default_value = (0.94, 0.96, 0.99, 1.0)
        bg.inputs["Strength"].default_value = 0.45

    lights = [
        ("KeyLight", "AREA", (4.2, -3.6, 5.2), 260.0, 3.5, (1.0, 0.98, 0.95)),
        ("FillLight", "AREA", (-4.5, -2.2, 3.0), 110.0, 4.5, (0.85, 0.93, 1.0)),
        ("RimLight", "AREA", (-1.5, 4.8, 3.8), 160.0, 3.0, (0.95, 0.98, 1.0)),
    ]
    for name, ltype, loc, energy, size, color in lights:
        ldata = bpy.data.lights.new(name=name, type=ltype)
        ldata.energy = energy
        ldata.color = color
        if hasattr(ldata, "size"):
            ldata.size = size
        lobj = bpy.data.objects.new(name=name, object_data=ldata)
        bpy.context.collection.objects.link(lobj)
        lobj.location = loc
        direction = Vector((0.0, 0.0, 0.5)) - lobj.location
        lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def setup_isometric_camera(
    target: tuple[float, float, float] = (0.0, 0.0, 0.5),
    distance: float = 5.2,
    ortho_scale: float | None = 3.8,
) -> bpy.types.Object:
    """아이소메트릭(또는 원근) 카메라를 생성해 타깃을 바라보도록 배치한다."""
    cam_data = bpy.data.cameras.new("IsoCamera")
    if ortho_scale is not None:
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = ortho_scale
    else:
        cam_data.type = "PERSP"
        cam_data.lens = 50.0

    cam_obj = bpy.data.objects.new("IsoCamera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    az = math.radians(45.0)
    el = math.radians(32.0)
    tx, ty, tz = target
    cam_obj.location = (
        tx + distance * math.cos(el) * math.cos(az),
        ty - distance * math.cos(el) * math.sin(az),
        tz + distance * math.sin(el),
    )
    direction = Vector(target) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam_obj
    return cam_obj


def configure_render(
    output_path: str,
    width: int = 1280,
    height: int = 720,
    samples: int = 32,
    engine: str | None = None,
    transparent: bool = True,
) -> None:
    """Blender 4.x / 5.x 버전에 호환되도록 렌더 엔진과 출력 옵션을 설정한다."""
    scene = bpy.context.scene
    valid_engines = [item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items]

    chosen = engine
    if not chosen or chosen not in valid_engines:
        for candidate in ("CYCLES", "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            # 헤드리스 CPU/Windows 안정성을 위해 CYCLES CPU 또는 EEVEE 중 지원되는 엔진 선택
            if candidate in valid_engines:
                chosen = candidate
                break

    # EEVEE 요청 시 4.x/5.x 이름 자동 매핑
    if engine in {"BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"}:
        if engine in valid_engines:
            chosen = engine
        elif "BLENDER_EEVEE" in valid_engines:
            chosen = "BLENDER_EEVEE"
        elif "BLENDER_EEVEE_NEXT" in valid_engines:
            chosen = "BLENDER_EEVEE_NEXT"

    scene.render.engine = chosen or valid_engines[0]
    if scene.render.engine == "CYCLES":
        scene.cycles.device = "CPU"
        scene.cycles.samples = samples
        if hasattr(scene.cycles, "use_denoising"):
            scene.cycles.use_denoising = True
    elif hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = samples

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
    scene.render.filepath = output_path


def normalize_objects(objs: list[bpy.types.Object], target_size: float = 2.2) -> None:
    """오브젝트 묶음의 바운딩박스를 원점 중심·목표 크기로 자동 정규화한다."""
    if not objs:
        return
    bpy.context.view_layer.update()
    coords: list[Vector] = []
    for obj in objs:
        if obj.type in {"MESH", "CURVE"}:
            for corner in obj.bound_box:
                coords.append(obj.matrix_world @ Vector(corner))
    if not coords:
        return

    min_v = Vector((min(c.x for c in coords), min(c.y for c in coords), min(c.z for c in coords)))
    max_v = Vector((max(c.x for c in coords), max(c.y for c in coords), max(c.z for c in coords)))
    center = (min_v + max_v) / 2.0
    extent = max((max_v - min_v).x, (max_v - min_v).y, (max_v - min_v).z, 1e-4)
    scale_factor = target_size / extent

    parent = bpy.data.objects.new("VizkitRoot", None)
    bpy.context.collection.objects.link(parent)
    for obj in objs:
        if obj.parent is None:
            obj.parent = parent
    parent.location = (-center.x * scale_factor, -center.y * scale_factor, -min_v.z * scale_factor)
    parent.scale = (scale_factor, scale_factor, scale_factor)


if __name__ == "__main__":
    params, out_path, render_cfg = parse_cli_args()
    reset_scene()
    setup_studio_lighting(hdri_path=params.get("hdri_path"))
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.85, location=(0, 0, 0.85))
    sphere = bpy.context.active_object
    sphere.data.materials.append(make_principled_material("PreviewMat", params.get("color", "#2E86AB"), 0.4, 0.2))
    setup_isometric_camera(target=(0, 0, 0.85), ortho_scale=3.2)
    if out_path:
        configure_render(out_path, **render_cfg)
        bpy.ops.render.render(write_still=True)
