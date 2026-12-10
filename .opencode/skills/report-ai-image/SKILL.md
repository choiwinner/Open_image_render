---
name: report-ai-image
description: 상업 이용 가능한 로컬 오픈소스 AI 모델(Z-Image-Turbo, FLUX.1 schnell)로 보고서 표지·개념 배경 이미지를 생성하고 한글 텍스트를 후처리 오버레이한다. AI 이미지 생성, 표지 배경, 컨셉 일러스트 요청 시 사용. ai image, generate illustration, cover background.
compatibility: opencode
license: MIT
---

## 언제 사용하나
표지 배경이나 추상적 개념 일러스트가 필요하며, 사용자 제공 이미지와 사내 라이브러리에서 적합한 이미지를 찾지 못했을 때 사용한다.

## 절차
1. `uv run python -m vizkit doctor --no-network`로 GPU 및 AI 백엔드 가용성을 먼저 확인한다.
   - GPU가 없거나 VRAM이 부족하면 실행을 중단하고 대안(`report-image-search`의 사내 라이브러리 또는 `report-infographic`)을 안내한다.
2. 사용자의 한국어 요청을 **영문 프롬프트**로 변환한다.
   - **중요**: AI 이미지 안에는 절대 글자를 넣지 않는다(한글 깨짐 방지). 글자가 필요하면 `overlay` 필드에 한국어 제목·부제를 지정해 Pretendard/한글 폰트로 후처리 합성한다.
3. 스타일 프리셋(`flat_corporate`, `isometric`, `minimal_line`, `photo_office`, `abstract_gradient`)을 고르고 JSON 명세를 작성한다.
4. 아래 명령을 실행한다.
5. 생성된 후보 이미지 경로와 `seed`/모델 정보(`manifest.json`)를 보고한다.

## JSON 명세 (최소 예시)
```json
{
  "prompt": "abstract corporate shield protecting geometric data network, clean composition",
  "style_preset": "flat_corporate",
  "width": 1024,
  "height": 576,
  "num_images": 4,
  "overlay": {
    "title": "2026년 4분기 컴플라이언스 보고",
    "subtitle": "정보보호 및 내부통제 현황",
    "position": "bottom_left"
  }
}
```

## 실행 명령
```bash
uv run python -m vizkit aiimg generate --spec <spec.json 경로>
```
이미 있는 이미지에 한글 제목만 얹을 때 (PPT에서 제목·부제를 직접 수정하려면 `--editable` 추가):
```bash
uv run python -m vizkit aiimg overlay <이미지 경로> --title "제목" --subtitle "부제" --editable
```

## 하지 말 것
- 금지 라이선스 모델(HunyuanImage, FLUX.1 dev, SD3 등)을 지정하지 말 것(엔진에서 자동 차단됨)
- 프롬프트에 텍스트·로고·실존 인물 얼굴 묘사를 넣지 말 것
