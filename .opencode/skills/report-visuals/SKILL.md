---
name: report-visuals
description: PPT 슬라이드나 컴플라이언스 주간 보고서용 비주얼(표, 차트, 일정, 다이어그램, 인포그래픽, AI 이미지, 3D 일러스트, 이미지 검색, 사용자 이미지 가공, PPT 조립)을 만드는 진입점 라우터 스킬. 보고서 이미지, 주간 보고서 패키지, 슬라이드 자료, 시각화 요청 시 가장 먼저 사용. report visuals, weekly compliance report, slide assets.
compatibility: opencode
license: MIT
---

## 언제 사용하나
사용자가 PPT 슬라이드·컴플라이언스 주간 보고서에 넣을 시각 자료를 요청했을 때, 요청 유형을 판별하고 적절한 하위 스킬로 안내한다.

## 절차
0. **CLI 호출 규칙**: `Open_image_render` 저장소 폴더에서는 `uv run python -m vizkit ...`을 사용하고, 다른 작업 폴더에서 전역 설치(`uv tool install --editable`)로 실행할 때는 `vizkit ...` 명령을 직접 사용한다(필요 시 `-o outputs`로 현재 폴더 출력 지정).
1. 환경 가용성을 먼저 확인한다(최초 1회 또는 기능 오류 시):
   ```bash
   uv run python -m vizkit doctor --no-network
   ```
   (웹 검색 가능 여부까지 보려면 `--no-network` 제거)
2. 아래 결정표로 하위 스킬을 고른다. 세부 판단 기준은 `references/decision-guide.md` 참고.
   - 행/열 데이터·현황표·체크리스트·이슈 목록 → `report-table`
   - 추이·비율·비교 수치·리스크 매트릭스 → `report-chart`
   - 일정·마일스톤·기한·주간 계획·규제 시행일 → `report-schedule`
   - 절차·결재 흐름·조직도·내부통제 프로세스 → `report-diagram` (PPTX 시 `--editable`로 네이티브 도형·화살표 생성)
   - KPI 요약·핵심 메시지·아이콘 카드·Before/After → `report-infographic`
   - 사용자가 이미지/스크린샷/사진/로고 경로를 제시 → `report-image-input`
   - 3D 계층 아키텍처·3D KPI 차트·텍스트 기반 3D 일러스트·인터랙티브 3D·무설치 3D → `report-3d-three`
   - 고품질 PBR·Cycles·Blender MCP 대화형 3D·2.5D 부조 → `report-3d-blender` (Blender 미설치 시 호환 템플릿은 Three.js 자동 폴백)
   - 표지 배경·개념 이미지 → **이미지 소스 우선순위** 적용
   - 산출물을 16:9 슬라이드로 묶기 → `report-pptx` (텍스트가 있는 모든 오브젝트는 반드시 편집 가능 네이티브 레이아웃 우선)
3. **이미지 소스 우선순위**:
   ① 사용자 제공 이미지(`report-image-input`) → ② 사내 라이브러리(`report-image-search`) → ③ 웹 검색(가능 시) → ④ AI 생성(GPU 가용 시 `report-ai-image`) → ⑤ 아이콘 인포그래픽(`report-infographic`, 항상 가능).
   `doctor`에서 불가능한 단계는 건너뛴다.
4. **"주간 컴플라이언스 보고서 패키지"** 요청 시 5종(KPI·점검현황표·이슈목록·차주일정·규제동향) PNG(컨플루언스 첨부용)와 **편집 가능한 100% 네이티브 PPTX**를 한 번에 생성한다:
   ```bash
   uv run python -m vizkit weekly --spec references/examples/weekly_compliance.json
   ```
   (PPTX도 이미지 슬라이드로 원할 때만 `--image-slides` 옵션 사용)
5. CLI 마지막 줄 JSON의 `ok`, `files`, `warnings`를 읽어 결과를 한국어로 보고한다.

## 결과 확인 및 사용자 보고 형식
- 생성된 파일 경로 목록과 `manifest.json` 위치 안내
- `warnings`가 비어 있지 않으면 내용을 그대로 알리고 수정안을 제안

## 하지 말 것
- Python 렌더링 스크립트를 즉석에서 처음부터 작성하지 말 것(반드시 `vizkit` CLI 사용)
- 금지 라이선스 모델(Hunyuan, FLUX dev, RMBG-2.0 등)을 요청하거나 설정하지 말 것
- 사용자 이미지를 외부 API로 업로드하지 말 것
