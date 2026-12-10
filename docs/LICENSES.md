# 오픈소스 라이선스 및 상업 이용 검토 기록

> 최종 확인일: **2026-12-09**
> 정책: 사내 보고서·PPT 제작 및 배포에 사용할 모든 라이브러리·모델·폰트·아이콘·이미지는 **상업 이용이 허용되고 대한민국 지역 제한이 없는 라이선스**만 사용한다.

---

## 1. 핵심 렌더링·문서 라이브러리 (기본 설치)

| 구성요소 | 버전(확인) | 라이선스 | 출처 URL | 비고 |
|---|---|---|---|---|
| Typer | 0.29.x | MIT | https://github.com/fastapi/typer | CLI 프레임워크 |
| Pydantic | 2.14.x | MIT | https://github.com/pydantic/pydantic | JSON 스키마 검증 |
| PyYAML | 6.0.x | MIT | https://github.com/yaml/pyyaml | 설정·테마 파싱 |
| Jinja2 | 3.1.x | BSD-3-Clause | https://github.com/pallets/jinja | HTML 템플릿 |
| Playwright (Python + Chromium) | 1.65.x | Apache-2.0 | https://github.com/microsoft/playwright-python | HTML→PNG 렌더링 |
| Matplotlib | 3.11.x | PSF 계열 | https://github.com/matplotlib/matplotlib | 차트 렌더링 (seaborn 미사용) |
| koreanize-matplotlib | 0.1.1 | MIT | https://github.com/ychoi-kr/koreanize-matplotlib | matplotlib 한글 폰트 설정 |
| Plotly + Kaleido | 7.2.x / 1.5.x | MIT | https://github.com/plotly/plotly.py | 선택 정적 차트 엔진 |
| python-pptx | 1.0.x | MIT | https://github.com/scanny/python-pptx | PPTX 조립·네이티브 표/차트 |
| Pillow | 13.0.x | MIT-CMU (HPND) | https://github.com/python-pillow/Pillow | 이미지 처리·오버레이 |
| OpenCV (`opencv-python-headless`) | 5.1.x | Apache-2.0 | https://github.com/opencv/opencv-python | 얼굴 마스킹·배경 분리·깊이 폴백 |
| vtracer | 1.0.x | MIT | https://github.com/visioncortex/vtracer | 래스터→SVG 벡터화 |
| scikit-learn / scikit-image | 1.9.x / 0.26.x | BSD-3-Clause | https://scikit-learn.org / https://scikit-image.org | 팔레트 KMeans / SSIM 테스트 |
| holidays | 0.110+ | MIT | https://github.com/vacanza/python-holidays | 대한민국 공휴일 음영 |
| openpyxl | 3.1.x | MIT | https://foss.heptapod.net/openpyxl/openpyxl | XLSX 표 입력 |
| httpx | 0.29.x | BSD-3-Clause | https://github.com/encode/httpx | HTTP 클라이언트 |
| Mermaid.js | 11.x | MIT | https://github.com/mermaid-js/mermaid | 다이어그램 렌더링 |
| Three.js (Core + Addons) | 0.170.0 | MIT | https://github.com/mrdoob/three.js | 오프라인 번들 경량 3D / WebGL (`three.bundle.min.js`) |

---

## 2. 폰트 및 아이콘

| 구성요소 | 라이선스 | 출처 URL | 비고 |
|---|---|---|---|
| Pretendard | SIL OFL-1.1 | https://github.com/orioncactus/pretendard | 상업 이용·임베딩 가능 |
| Noto Sans KR | SIL OFL-1.1 | https://fonts.google.com/noto/specimen/Noto+Sans+KR | 폴백 한글 폰트 |
| 번들 24×24 SVG 아이콘 | MIT | `vizkit/theme/icons/catalog.py` | 자체 경량 스트로크 SVG |

---

## 3. AI 모델 및 선택 확장 (상업 이용 가능)

| 용도 | 모델 / 도구 | 라이선스 | 출처 URL | 비고 |
|---|---|---|---|---|
| 텍스트→이미지 (1순위) | Tongyi-MAI / Z-Image-Turbo | Apache-2.0 | https://huggingface.co/Tongyi-MAI/Z-Image-Turbo | 12~16GB VRAM 권장 |
| 텍스트→이미지 (대안) | black-forest-labs / FLUX.1-schnell | Apache-2.0 | https://huggingface.co/black-forest-labs/FLUX.1-schnell | |
| 지시 기반 이미지 편집 | Qwen / Qwen-Image-Edit | Apache-2.0 | https://huggingface.co/Qwen | 24GB+ VRAM (양자화 시 감소) |
| 배경 제거 | ZhengPeng7 / BiRefNet | MIT | https://github.com/ZhengPeng7/BiRefNet | |
| 업스케일 | Real-ESRGAN | BSD-3-Clause | https://github.com/xinntao/Real-ESRGAN | |
| 이미지→3D | microsoft / TRELLIS | MIT | https://github.com/microsoft/TRELLIS | 16GB+ VRAM, 서드파티 서브모듈 개별 확인 필요 |
| 객체 분할 | Meta SAM 2 | Apache-2.0 | https://github.com/facebookresearch/sam2 | |
| 깊이 추정 (2.5D 부조) | Depth-Anything-V2-Small | Apache-2.0 | https://huggingface.co/depth-anything/Depth-Anything-V2-Small-hf | **반드시 Small만 사용** |
| 사내 라이브러리 의미 검색 | Google SigLIP | Apache-2.0 | https://huggingface.co/google | |
| OCR / 표 구조 인식 | PaddleOCR / PP-Structure | Apache-2.0 | https://github.com/PaddlePaddle/PaddleOCR | |
| VLM 자가 검수 (선택) | Qwen2.5-VL-7B-Instruct | Apache-2.0 | https://huggingface.co/Qwen/Qwen2.5-VL-7B-Instruct | **7B만 사용** |
| Blender | Blender 4.x / 5.x | GPL-3.0 | https://www.blender.org | 산출 이미지/영상은 사용자 소유로 제한 없음 |
| Blender MCP | ahujasid / blender-mcp (`mcp-for-blender`) | MIT | https://github.com/ahujasid/blender-mcp | Hyper3D·Sketchfab 비활성 유지 |

---

## 4. 사용 금지 목록 (`vizkit/license_guard.py`에서 코드 차단)

| 금지 대상 | 차단 사유 | 허용 대안 |
|---|---|---|
| **Hunyuan3D / HunyuanImage 계열** | Tencent 라이선스에서 **대한민국·EU·UK 제외** | Z-Image-Turbo / TRELLIS |
| **BRIA RMBG-2.0** | CC BY-NC 4.0 (비상업) | BiRefNet (MIT) |
| **FLUX.1 [dev] / Kontext [dev]** | Non-Commercial 라이선스 | FLUX.1-schnell / Qwen-Image-Edit |
| **Stable Diffusion 3.x / SF3D / SV3D** | Stability Community License(매출 제한) | Z-Image-Turbo / TRELLIS |
| **Qwen2.5-VL 3B / 72B** | 비-Apache 별도 라이선스 | Qwen2.5-VL-7B (Apache-2.0) |
| **Depth Anything V2 Base/Large/Giant** | CC BY-NC 4.0 (비상업) | Depth-Anything-V2-Small (Apache-2.0) |
| **potrace** | GPL | vtracer (MIT) |

---

## 5. 분기별 라이선스 재점검 체크리스트
- [ ] 신규 모델 추가 전 모델 카드의 `LICENSE` 파일과 지역 제한 조항 확인
- [ ] `pytest tests/test_license_guard.py` 실행하여 금지 모델 차단 동작 확인
- [ ] `outputs/*/manifest.json`에 외부 이미지의 `attribution_text` 및 라이선스가 누락 없이 기록되는지 표본 점검
