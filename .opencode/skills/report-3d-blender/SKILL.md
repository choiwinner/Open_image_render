---
name: report-3d-blender
description: Blender(MCP 또는 헤드리스)로 3D 아이소메트릭 아이콘, 3D 막대 그래프, 로고 입체화(SVG 돌출), 2.5D 부조, 3D 모니터 목업, .glb 쇼케이스를 투명 배경 PNG로 렌더링한다. 3D 아이콘, 블렌더, 입체 로고, 아이소메트릭 3D 요청 시 사용. blender, 3d icon, isometric 3d, svg extrude.
compatibility: opencode
license: MIT
---

## 언제 사용하나
표지·섹션 간지에 들어갈 입체감 있는 3D 아이콘, 3D KPI 막대, 사용자 로고의 3D 돌출, 스크린샷 3D 모니터 목업, `.glb` 모델 스튜디오 렌더를 만들 때 사용한다.

## 절차
1. `uv run python -m vizkit doctor --no-network`로 Blender 설치 여부를 확인한다.
2. 사용 가능한 검증 템플릿 8종을 확인한다:
   ```bash
   uv run python -m vizkit blender list-templates
   ```
   - 기본 템플릿: `iso_icon`(shield/lock/document/scale/server), `kpi_bars_3d`, `product_mockup`, `scene_lighting`
   - 사용자 이미지 연계: `svg_extrude`, `glb_showcase`, `depth_relief`, `screen_mockup`
3. JSON 명세(`BlenderSpec`)를 작성한다.
4. **실행 방식 선택**:
   - **헤드리스(권장, 항상 안정적)**: `uv run python -m vizkit blender render --spec <spec.json>`
   - **Blender MCP 연동 시**: `uv run python -m vizkit blender mcp-script --spec <spec.json>`으로 검증된 bpy 코드를 얻어 `blender` MCP의 `execute_blender_code`로 전달한다.
5. 생성된 투명 PNG 경로를 사용자에게 보고한다.

## JSON 명세 (최소 예시)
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

## 실행 명령
```bash
uv run python -m vizkit blender render --spec <spec.json 경로>
```

## 하지 말 것
- 복잡한 bpy 스크립트를 처음부터 직접 작성하지 말 것(반드시 검증된 8종 템플릿 활용)
- blender-mcp의 Hyper3D Rodin, Sketchfab 외부 상용 기능은 호출하지 말 것
