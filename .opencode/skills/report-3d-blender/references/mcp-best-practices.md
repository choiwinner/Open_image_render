# Blender 5.x MCP 실전 모델링·렌더링 및 편집 가능 PPTX 연계 노하우

Blender MCP(`execute_blender_code` + `look`)로 반도체 적층 단면(예: HBM4), 하드웨어 구조도, 아키텍처 3D 비주얼을 **실패 없이 고품질로 생성하고 PowerPoint에서 텍스트를 100% 편집 가능하게 연결**하기 위한 검증 패턴 모음입니다.

---

## 1. Blender 4.x / 5.x 버전·로케일 안전 코드 패턴

### ① 셰이더 노드는 절대 이름(`"Principled BSDF"`)이 아닌 `type`으로 조회
한국어 등 비영어권 Blender UI에서는 노드 이름이 번역되므로 반드시 `node.type`을 사용합니다.
```python
def make_mat(name, base_color, metallic=0.2, roughness=0.3, emission=None, emission_strength=0.0, coat=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat
```

### ② Cycles GPU(OPTIX/CUDA) + AgX 색상공간 안전 설정
```python
try:
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 96
    scene.cycles.use_denoising = True
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        prefs.compute_device_type = "OPTIX"
        prefs.get_devices()
        if any(d.type in ("OPTIX", "CUDA") for d in prefs.devices):
            for d in prefs.devices:
                if d.type in ("OPTIX", "CUDA"):
                    d.use = True
            scene.cycles.device = "GPU"
    except Exception:
        pass
except TypeError:
    pass  # Cycles 미지원 시 기존 EEVEE 유지

vt_items = [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
scene.view_settings.view_transform = "AgX" if "AgX" in vt_items else "Filmic"
scene.render.film_transparent = True
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
```

---

## 2. 엔지니어링·하드웨어 3D 품질을 높이는 모델링·셰이딩 팁

### ① 평면 셰이딩 뭉개짐 방지 (Flat 평면 + Smooth 베벨 분리)
베벨 큐브 전체에 `poly.use_smooth = True`를 적용하면 실리콘 웨이퍼·기판 상면이 볼록하게 번져 보입니다. 큰 평면 폴리곤만 Flat으로 되돌리면 가공된 금속·실리콘처럼 날카로운 반사가 살아납니다.
```python
for obj in scene.objects:
    if obj.type != "MESH":
        continue
    if any(k in obj.name for k in ("Solder", "Bumps", "TSV", "Pads", "Collars")):
        continue
    for poly in obj.data.polygons:
        poly.use_smooth = (poly.area <= 0.04)
```

### ② 대량 반복 미세 소자(TSV·마이크로범프·솔더볼)는 `bmesh` 1개 메시로 결합
`bpy.ops.mesh.primitive_*`를 루프로 수백 번 호출하면 매우 느리고 씬 트리가 지저분해집니다. `bmesh` 하나로 생성해 단일 오브젝트로 합치면 1초 미만으로 생성됩니다.
```python
def add_instanced_grid(name, shape_kind, radius, height, points, mat):
    bm = bmesh.new()
    for (x, y, z) in points:
        xf = Matrix.Translation((x, y, z))
        if shape_kind == "sphere":
            bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=10, radius=radius, matrix=xf)
        else:
            bmesh.ops.create_cone(
                bm, cap_ends=True, cap_tris=False, segments=14,
                radius1=radius, radius2=radius, depth=height, matrix=xf
            )
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    bpy.context.scene.collection.objects.link(obj)
    return obj
```

### ③ 내부 구조를 보여주는 컷어웨이(Cutaway) + 망원 스튜디오 카메라
- **단면 컷어웨이**: 적층 레이어 일부를 L자형 2D 폴리곤(`bmesh`)으로 돌출해 전면 코너를 절개하면 내부 구리 TSV 기둥·본딩 패드가 명확히 보입니다.
- **카메라**: `lens = 54~60mm` 망원 렌즈를 쓰고, `look(mode="camera", shading="rendered", max_size=768)` 프리뷰에서 **하단 모서리·솔더볼까지 4면 여백이 확보되었는지** 확인한 뒤 최종 96샘플 렌더를 실행합니다.
- **조명**: 전면 좌상단 키 소프트박스 + 후면 쿨 림 라이트(적층 베벨 하이라이트용) + 전면 우측 필 라이트 + 하단 저각 바운스 라이트(기판 아래 솔더볼·범프 강조용).

---

## 3. Blender 3D + PPTX 100% 편집 가능 텍스트 결합 패턴

Blender 씬에 한글 텍스트를 굽지 않고, 최종 렌더 직전에 `world_to_camera_view()`로 각 부위의 2D 정규화 좌표를 추출합니다.

```python
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

bpy.context.view_layer.update()  # 카메라 행렬 최신화 필수!

# Blender Y는 하단=0, 상단=1이므로 PPTX용 top-left 기준(1.0 - co.y)으로 변환
co = world_to_camera_view(scene, cam_obj, Vector((-0.62, -1.25, 2.02)))
anchor = {"anchor_x": round(float(co.x), 4), "anchor_y": round(float(1.0 - co.y), 4)}
```

추출한 좌표를 `PptxSpec`의 `layout: "annotated_image"`와 `type: "leader_callout"`에 넣으면, PowerPoint에서 중앙에 투명 3D PNG가 배치되고 좌/우에 **편집 가능한 네이티브 콜아웃 카드와 점선 지시선**이 자동 정렬됩니다:

```json
{
  "title": "HBM4 3D 단면 구조",
  "layout": "annotated_image",
  "images": ["outputs/20261211/blender_hbm4_architecture_001.png"],
  "annotations": [
    {
      "type": "leader_callout",
      "side": "left",
      "anchor_x": 0.3564,
      "anchor_y": 0.4236,
      "box_y_pct": 0.50,
      "badge": "VERTICAL INTERCONNECT",
      "title": "Copper TSV · 하이브리드 본딩",
      "subtitle": "수천 개 수직 구리 비아 · Cu-Cu 직접 접합",
      "color": "#D9822B"
    }
  ]
}
```
- 좌측/우측 각각 3개 콜아웃 배치 시 `box_y_pct`를 `0.17`, `0.50`, `0.83`으로 두면 겹침 없이 균형 잡힌 슬라이드가 생성됩니다.
