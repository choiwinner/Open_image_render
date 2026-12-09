---
name: report-image-search
description: 사내 승인 이미지 라이브러리(오프라인) 또는 상업 이용 가능 웹 이미지(Openverse, Wikimedia Commons — 인터넷 허용 시 선택 기능)에서 보고서용 이미지를 찾고 출처·라이선스를 자동 기록한다. 이미지 검색, 스톡 사진 찾기, 사내 이미지 검색 요청 시 사용. image search, stock photo, local library.
compatibility: opencode
license: MIT
---

## 언제 사용하나
보고서에 쓸 배경 사진이나 개념 이미지를 사내 승인 라이브러리(`library/`) 또는 외부 오픈 라이선스 저장소에서 찾을 때 사용한다.

## 절차
1. `uv run python -m vizkit doctor`로 `local_library`와 `web_search.online_available` 상태를 확인한다.
   - **둘 다 불가하면** 검색을 중단하고 라우터의 다음 우선순위(`report-ai-image` 또는 `report-infographic`)를 안내한다.
2. **사내 라이브러리 우선 검색**(오프라인 가능):
   ```bash
   uv run python -m vizkit library search --query "보안" --n 12
   ```
   - 콘택트시트 PNG를 사용자에게 보여주고 번호 선택을 받은 뒤 원본을 가져온다:
     ```bash
     uv run python -m vizkit library fetch --id 1
     ```
3. **웹 검색**(인터넷 허용 시):
   - **보안 필수**: 검색어에서 고객명·사건명·내부 코드명을 완전히 제거하고 **일반 영문 개념어**로 변환한다(예: `"data security office concept"`).
   ```bash
   uv run python -m vizkit search query --query "data security concept" --n 12
   ```
   - 콘택트시트 PNG를 보여주고 사용자 선택 번호로 원본을 내려받는다:
     ```bash
     uv run python -m vizkit search fetch --id 3 --cache <출력된 cache_path>
     ```
4. 반환된 `attribution_text`(CC BY 계열 출처 문구)를 슬라이드 하단에 넣도록 안내한다.

## 하지 말 것
- 사내 기밀 키워드·고객사명·실제 사건명을 웹 검색어에 넣지 말 것
- 썸네일 확인 없이 임의로 이미지를 내려받지 말 것
- NC(비상업) 또는 ND(변경금지) 라이선스 이미지를 사용하지 말 것
