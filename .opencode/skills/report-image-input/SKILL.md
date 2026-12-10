---
name: report-image-input
description: 사용자가 제공한 이미지(스크린샷, 증빙 사진, 로고, 표 캡처, 제품 사진)를 분석(inspect), 정리(clean), 민감정보 마스킹(redact), 박스·화살표·콜아웃 주석(annotate), 표·색상 추출(extract), SVG 벡터화(vectorize), 디바이스 목업(mockup), 3D 모델링(to3d)한다. 사용자 이미지, 스크린샷 편집, 개인정보 가리기, 모자이크, 콜아웃, 로고 벡터화, 로고 3D 요청 시 사용. user image, screenshot redact, annotate, mockup, vectorize, image to 3d.
compatibility: opencode
license: MIT
---

## 언제 사용하나
사용자가 `inputs/` 폴더에 이미지를 넣었거나 파일 경로를 알려주며 보고서/PPT에 맞게 가공·마스킹·주석·재렌더·3D화를 요청할 때 사용한다.

## 절차
1. **반드시 분석(`inspect`)부터 실행한다**(LLM이 이미지를 직접 보지 못해도 메타·OCR·민감정보·유형을 텍스트 JSON으로 얻을 수 있음):
   ```bash
   uv run python -m vizkit img inspect <이미지 경로>
   ```
2. 처리 전 사용자에게 **사용 권한 확인 문구**를 1회 안내한다.
3. `inspect` 결과에서 `redact_recommended: true`이면(개인정보·얼굴 감지), 다른 작업보다 먼저 **민감정보 마스킹**을 권고한다:
   ```bash
   uv run python -m vizkit img redact <경로> --dry-run
   uv run python -m vizkit img redact <경로> --style blur
   ```
4. 요청에 맞는 작업을 실행한다:
   - 정리/EXIF 제거/크롭/누끼: `uv run python -m vizkit img clean <경로> --aspect 16:9` (`--remove-bg`, `--upscale 2.0`)
   - 주석(빨간 박스·화살표·번호 콜아웃): `uv run python -m vizkit img annotate <경로> --spec <annotations.json> --editable` (PPT용은 `--editable`로 네이티브 도형·텍스트 분리)
   - 디바이스 목업(노트북/모니터/휴대폰/브라우저): `uv run python -m vizkit img mockup <경로> --device laptop --caption "점검 대시보드" --editable` (PPT용은 `--editable`로 제목·캡션 분리)
   - 색상 팔레트(+커스텀 테마 YAML): `uv run python -m vizkit img extract-palette <경로> --save-theme`
   - 표 이미지 → 데이터 추출: `uv run python -m vizkit img extract-table <경로>` → 추출 JSON을 `vizkit table`로 재렌더
   - 로고 SVG 벡터화: `uv run python -m vizkit img vectorize <경로>`
   - 이미지 → 3D 모델링: `uv run python -m vizkit img to3d <경로> --mode auto` (`svg_extrude` | `depth_relief` | `screen_mockup` | `trellis`)
   - AI 지시 편집(GPU 12GB+): `uv run python -m vizkit img edit <경로> --instruction "..."`
5. 결과 파일 경로와 `manifest.json` 기록 내용을 보고한다.

## 하지 말 것
- 사용자 제공 이미지를 절대 외부 API나 웹 검색으로 업로드하지 말 것
- 실존 인물 얼굴을 생성·변형(딥페이크/성형/표정 변경)하지 말 것(보호 목적의 `redact` 블러만 허용)
