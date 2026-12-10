---
name: report-3d-blender
description: Blender(MCP 또는 헤드리스)로 3D 아이소메트릭 아이콘, 3D 막대 그래프, 로고 입체화(SVG 돌출), 2.5D 부조, 3D 모니터 목업, .glb 쇼케이스, 그리고 커스텀 엔지니어링·하드웨어 3D 단면(HBM4 적층 구조 등)을 투명 배경 PNG로 렌더링한다. 3D 아이콘, 블렌더, 입체 로고, 아이소메트릭 3D, 반도체·하드웨어 3D 단면도 요청 시 사용. blender, 3d icon, isometric 3d, svg extrude, cutaway 3d.
compatibility: opencode
license: MIT
---

## 언제 사용하나
- 표지·섹션 간지에 들어갈 고품질 PBR·Cycles 3D 아이콘, 3D KPI 막대, 로고 SVG 돌출, 3D 모니터 목업, `.glb` 쇼케이스가 필요할 때 사용한다.
- **Blender MCP가 연결된 환경**에서 반도체 적층 구조(예: HBM4), 장비 단면도, 커스텀 제품·아키텍처 3D 일러스트를 정밀하게 제작할 때 사용한다.

## 절차
1. 환경 확인:
   - CLI 점검: `uv run python -m vizkit doctor --no-network` (Blender 미설치 시 호환 4종 템플릿은 Three.js 자동 폴백)
   - **Blender MCP 사용 시 반드시 먼저** `get_addon_status`와 `get_scene_info`를 호출해 Blender 버전(4.x/5.x)과 외부 상용 생성기(`hyper3d`, `sketchfab`, `hunyuan3d`) 비활성(`off`) 상태를 확인한다.
2. 작업 유형에 따라 실행 방식을 고른다:
   - **정형 템플릿 8종(헤드리스/MCP 코드 생성)**:
     ```bash
     uv run python -m vizkit blender list-templates
     uv run python -m vizkit blender render --spec <spec.json 경로>
     # 또는 MCP 전송용 코드 출력
     uv run python -m vizkit blender mcp-script --spec <spec.json 경로>
     ```
   - **커스텀 엔지니어링·단면 3D (Blender MCP 대화형 제작)**:
     상세 코드 패턴은 `references/mcp-best-practices.md`를 참고해 `execute_blender_code`로 절차적 `bpy`/`bmesh` 씬을 구축한다.
3. **2단계 시각 검수 루프 (필수)**:
   - 씬 구성 직후 `look(mode="camera", shading="rendered", max_size=768)` 저샘플 프리뷰로 **모서리 잘림·하단 여백·평면 셰이딩 뭉개짐·가시성**을 확인한다.
   - 카메라·조명·셰이딩을 보정한 뒤 최종 고해상도(예: 1800×1120, Cycles 64~96 샘플 + Denoising, `film_transparent=True`) 투명 PNG를 `outputs/<YYYYMMDD>/`에 저장한다.
4. **PPTX 편집 가능 텍스트 분리 연계 (핵심)**:
   - Blender 씬 안에 한글 텍스트를 3D로 굽지 않는다(폰트 깨짐·PPT 수정 불가).
   - 대신 렌더 스크립트에서 `bpy_extras.object_utils.world_to_camera_view(scene, cam, pt)`로 각 부위의 **정규화 2D 좌표(`anchor_x = co.x`, `anchor_y = 1.0 - co.y`)**를 JSON으로 함께 출력한다.
   - 이 투명 PNG와 2D 좌표를 `report-pptx`의 `layout: "annotated_image"` + `type: "leader_callout"`에 연결하면 **실사급 3D 이미지 + PowerPoint 네이티브 편집 가능 콜아웃·지시선**이 완성된다.

## Blender 5.x MCP 필수 노하우 요약 (상세: `references/mcp-best-practices.md`)
- **로케일 안전 노드 조회**: 셰이더 노드는 이름 대신 타입으로 조회 (`next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")`).
- **엔진·색상공간 안전 분기**: `CYCLES`/`BLENDER_EEVEE`와 `AgX`/`Filmic`은 버전별 식별자가 다르므로 `try/except TypeError` 및 `bl_rna.properties[...].enum_items` 확인 후 지정.
- **날카로운 평면 셰이딩**: 실리콘·기판·금속판에 전체 Smooth를 걸면 평면이 볼록하게 뭉개지므로 **큰 평면 폴리곤(`poly.area > 0.04`)은 Flat(`use_smooth=False`), 작은 베벨·구·기둥만 Smooth** 처리.
- **대량 반복 소자 최적화**: 솔더볼·범프·TSV 등 수십~수백 개 소자는 `bpy.ops` 반복 대신 **`bmesh` 단일 메시로 결합**.
- **카메라·조명 기본값**: 광각 왜곡을 피하는 **54~60mm 망원 렌즈** + 3점 Area 소프트박스(전면 키·후면 쿨 림·하단 바운스) + `film_transparent = True`.

## JSON 명세 (정형 템플릿 최소 예시)
```json
{
  "template": "iso_icon",
  "title": "보안방패",
  "params": {"icon": "shield", "primary_color": "#1F3A5F", "accent_color": "#2E86AB"},
  "width": 1024,
  "height": 1024,
  "transparent": true
}
```

## 하지 말 것
- Blender 안에 수정이 필요한 한글 설명 텍스트를 3D 오브젝트로 굽지 말 것(반드시 `world_to_camera_view` + `leader_callout`으로 PPTX 텍스트 분리)
- `look`으로 카메라 프레이밍·잘림을 확인하지 않고 최종 고샘플 렌더만 돌리지 말 것
- blender-mcp의 Hyper3D Rodin, Sketchfab, Hunyuan3D 등 외부 상용·지역제한 생성기를 호출하지 말 것
