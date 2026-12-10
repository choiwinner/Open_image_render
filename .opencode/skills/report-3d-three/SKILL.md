---
name: report-3d-three
description: Blender 설치 없이 Three.js(WebGL)로 3D 계층 아키텍처, 3D KPI 막대, 3D 프로세스 흐름, 3D 아이소메트릭 아이콘, SVG 로고 돌출, 3D 화면 목업, 자연어 텍스트 기반 3D 컨셉 이미지를 생성한다. 인터랙티브 HTML(--html)과 텍스트 분리형 편집 가능 PPTX(--editable)를 함께 지원한다. three.js, 3D 아키텍처, 3D 계층도, 텍스트로 3D 이미지, 무설치 3D, 인터랙티브 3D 요청 시 사용.
compatibility: opencode
license: MIT
---

## 언제 사용하나
- Blender가 설치되어 있지 않거나, 빠르게 3D 보고서 비주얼(3D 계층 아키텍처, 3D KPI 차트, 3D 단계 흐름, 3D 아이콘, 로고 돌출, 3D 모니터 목업)이 필요할 때 사용한다.
- 사용자가 **자연어 텍스트(문구·키워드·절차·수치)를 주고 거기에 맞는 3D 이미지**를 만들어 달라고 요청할 때 `vizkit three from-text`를 사용한다.
- 사내 위키·웹 리포트용 **회전 가능한 인터랙티브 3D HTML**(`--html`)이나, **PowerPoint에서 텍스트·콜아웃을 직접 수정할 수 있는 3D 슬라이드**(`--editable`)가 필요할 때 사용한다.

## 핵심 규칙 (PPTX 편집 가능 우선)
- PPT에 넣을 3D 자료는 반드시 `--editable` 옵션을 붙이거나 `report-pptx`에서 `layout: "native_three"`를 사용한다.
- 그러면 Three.js가 **텍스트 없는 순수 3D 투명 PNG**와 **2D 투영 좌표**를 생성하고, PowerPoint에서는 **모든 제목·수치·계층 설명·지시선이 편집 가능한 네이티브 도형·텍스트박스**로 배치된다.

## 절차
1. 사용 가능한 템플릿 7종을 확인한다:
   ```bash
   uv run python -m vizkit three list-templates
   ```
   - `layered_arch`: 3D 계층 아키텍처 (컴플라이언스 3선 방어, 보안/클라우드 계층)
   - `kpi_bars_3d`: 3D KPI 막대 그래프 (수치·축 라벨·목표 기준 평면)
   - `flow_3d`: 3D 아이소메트릭 단계·프로세스 흐름도
   - `concept_scene`: 자연어 텍스트 기반 3D 컨셉 일러스트 (중앙 핵심 오브젝트 + 위성 노드)
   - `iso_icon`: 3D 아이소메트릭 아이콘 12종 (`shield`, `lock`, `server`, `cloud`, `database`, `scale`, `document`, `search`, `alert`, `users`, `globe`, `cube_core`)
   - `svg_extrude`: SVG 로고 3D 돌출
   - `screen_mockup`: 3D 노트북/모니터 스크린샷 목업
2. **자연어 텍스트에서 바로 생성**할 때:
   ```bash
   uv run python -m vizkit three from-text --text "개인정보 보호 3단계: 수집 암호화 → 접근 통제 → 상시 감사" --editable --html
   ```
3. **세밀한 구조화 명세(`ThreeSpec` JSON)**가 필요할 때:
   ```bash
   uv run python -m vizkit schema three
   uv run python -m vizkit three render --spec <spec.json 경로> --theme compliance --editable --html
   ```
4. 생성된 PNG, 인터랙티브 HTML(선택), 편집 가능 PPTX(선택) 경로와 `manifest.json` 위치를 보고한다.

## JSON 명세 (최소 예시)
```json
{
  "title": "컴플라이언스 3선 방어 체계",
  "subtitle": "전사 내부통제 거버넌스 3D 아키텍처",
  "template": "layered_arch",
  "layers": [
    {"badge": "3선 방어", "title": "내부감사팀", "subtitle": "독립적 적정성 검증 및 이사회 보고", "icon": "search"},
    {"badge": "2선 방어", "title": "컴플라이언스 · 정보보호", "subtitle": "정책 수립, 리스크 모니터링, 상시 점검", "icon": "shield"},
    {"badge": "1선 방어", "title": "현업 운영 부서", "subtitle": "일상 업무 통제 및 자율 점검 이행", "icon": "users"}
  ],
  "editable_pptx": true,
  "export_html": true
}
```

## 하지 말 것
- 즉석에서 커스텀 HTML/Three.js 코드를 직접 작성하지 말 것(반드시 검증된 `vizkit three` CLI와 오프라인 번들 사용)
- 외부 CDN Three.js 스크립트 URL에 의존하는 파일을 만들지 말 것
- PPT에 넣을 텍스트가 많은 3D 자료를 텍스트가 구워진 PNG 한 장으로만 넣지 말 것(`--editable` 또는 `native_three` 사용)
