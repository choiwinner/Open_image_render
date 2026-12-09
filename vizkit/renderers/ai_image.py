"""로컬 AI 이미지 생성기(diffusers / ComfyUI 백엔드, 상업 라이선스 가드, 한글 오버레이 후처리)."""

from __future__ import annotations

import json
import random
import time
from pathlib import Path
from typing import Any

import httpx

from vizkit.config import PROJECT_ROOT, Settings, detect_gpu, load_settings
from vizkit.license_guard import assert_model_allowed
from vizkit.manifest import allocate_output_path
from vizkit.renderers.image_input.clean import clean_image
from vizkit.renderers.postprocess import overlay_text
from vizkit.schemas.specs import AIImageSpec

STYLE_PROMPTS: dict[str, str] = {
    "flat_corporate": (
        "clean modern flat corporate vector illustration, navy blue and teal palette, "
        "minimal geometric shapes, plenty of whitespace, editorial business presentation style, no text"
    ),
    "isometric": (
        "clean 3D isometric business illustration, soft studio lighting, smooth matte surfaces, "
        "corporate navy and sky blue accents, white background, no text"
    ),
    "minimal_line": (
        "minimalist technical line art illustration on pure white background, crisp dark navy lines, "
        "subtle teal accent fills, clean corporate report style, no text"
    ),
    "photo_office": (
        "professional editorial architectural photograph of a modern glass office and clean desk, "
        "soft natural daylight, shallow depth of field, no people faces, no logos, no text"
    ),
    "abstract_gradient": (
        "subtle executive presentation cover background, deep navy to slate blue smooth geometric gradient, "
        "clean minimalist lighting, high resolution, no text"
    ),
    "custom": "",
}

COMFY_WORKFLOW_TEMPLATE = PROJECT_ROOT / "vizkit" / "templates" / "assets" / "comfy_t2i_workflow.json"


def compose_prompt(spec: AIImageSpec) -> str:
    """스타일 프리셋과 사용자 영문 프롬프트를 결합한다."""
    style_suffix = STYLE_PROMPTS.get(spec.style_preset, "")
    if style_suffix:
        return f"{spec.prompt.strip()}, {style_suffix}"
    return spec.prompt.strip()


def _generate_via_comfyui(
    spec: AIImageSpec,
    full_prompt: str,
    seed: int,
    output_dir: Path | None,
    settings: Settings,
) -> list[Path]:
    """사내 ComfyUI 서버 HTTP API로 워크플로 JSON을 큐 등록하고 생성 이미지를 받아온다."""
    base_url = settings.ai_image.comfyui_url.rstrip("/")
    if not COMFY_WORKFLOW_TEMPLATE.exists():
        raise FileNotFoundError(f"ComfyUI 워크플로 템플릿이 없습니다: {COMFY_WORKFLOW_TEMPLATE}")

    workflow = json.loads(COMFY_WORKFLOW_TEMPLATE.read_text(encoding="utf-8"))
    # 기본 플레이스홀더 치환
    raw_str = json.dumps(workflow)
    raw_str = (
        raw_str.replace("__PROMPT__", full_prompt.replace('"', "'"))
        .replace("__NEGATIVE__", spec.negative_prompt.replace('"', "'"))
        .replace("__SEED__", str(seed))
        .replace("__WIDTH__", str(spec.width))
        .replace("__HEIGHT__", str(spec.height))
        .replace("__STEPS__", str(spec.steps))
    )
    payload = {"prompt": json.loads(raw_str)}

    files: list[Path] = []
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(f"{base_url}/prompt", json=payload)
        resp.raise_for_status()
        prompt_id = resp.json()["prompt_id"]

        # 완료 폴링(최대 180초)
        deadline = time.time() + 180
        history_item: dict[str, Any] | None = None
        while time.time() < deadline:
            h_resp = client.get(f"{base_url}/history/{prompt_id}")
            h_data = h_resp.json()
            if prompt_id in h_data:
                history_item = h_data[prompt_id]
                break
            time.sleep(2.0)

        if not history_item:
            raise TimeoutError(f"ComfyUI 작업({prompt_id}) 응답 시간이 초과되었습니다.")

        for node_out in history_item.get("outputs", {}).values():
            for img_info in node_out.get("images", []):
                img_resp = client.get(
                    f"{base_url}/view",
                    params={
                        "filename": img_info["filename"],
                        "subfolder": img_info.get("subfolder", ""),
                        "type": img_info.get("type", "output"),
                    },
                )
                img_resp.raise_for_status()
                out_path = allocate_output_path("aiimg_comfy", "png", output_dir=output_dir, settings=settings)
                out_path.write_bytes(img_resp.content)
                files.append(out_path)
    return files


def _generate_via_diffusers(
    spec: AIImageSpec,
    model_id: str,
    full_prompt: str,
    seed: int,
    output_dir: Path | None,
    settings: Settings,
) -> list[Path]:
    """diffusers 로컬 GPU 추론으로 이미지를 생성한다."""
    gpu = detect_gpu()
    if not gpu["available"]:
        raise RuntimeError(
            "로컬 AI 이미지 생성을 위한 NVIDIA GPU가 감지되지 않았습니다. "
            "대안: `report-image-input`(사용자 이미지), `report-image-search`(사내 라이브러리), "
            "`report-infographic`(아이콘 인포그래픽)을 사용해 주세요."
        )
    if gpu["vram_mb"] < 8000:
        raise RuntimeError(
            f"감지된 GPU({gpu['name']}, {gpu['vram_mb']}MB VRAM)는 {model_id} 로컬 실행에 부족합니다(권장 12GB+ VRAM). "
            "사내 GPU 서버의 ComfyUI(`ai_image.backend: comfyui`)를 연결하거나 아이콘 인포그래픽을 사용해 주세요."
        )

    try:
        import torch  # type: ignore[import-not-found]
        from diffusers import AutoPipelineForText2Image  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "AI 이미지 추론 패키지가 미설치되어 있습니다. `uv sync --extra ai`를 실행해 주세요."
        ) from exc

    pipe = AutoPipelineForText2Image.from_pretrained(model_id, torch_dtype=torch.bfloat16)
    pipe.enable_model_cpu_offload()

    files: list[Path] = []
    for idx in range(spec.num_images):
        cur_seed = seed + idx
        gen = torch.Generator(device="cpu").manual_seed(cur_seed)
        image = pipe(
            prompt=full_prompt,
            width=spec.width,
            height=spec.height,
            num_inference_steps=spec.steps,
            generator=gen,
        ).images[0]
        out_path = allocate_output_path(f"aiimg_c{idx + 1}", "png", output_dir=output_dir, settings=settings)
        image.save(out_path)
        files.append(out_path)
    return files


def generate_ai_image(
    spec: AIImageSpec,
    output_dir: Path | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """AIImageSpec으로 이미지를 생성하고 필요 시 배경제거·업스케일·한글 오버레이를 적용한다."""
    cfg = settings or load_settings()
    if cfg.ai_image.backend is False:
        raise RuntimeError("AI 이미지 생성이 설정(`ai_image.backend: false`)에서 비활성화되어 있습니다.")

    model_id = spec.model or cfg.ai_image.default_model
    assert_model_allowed(model_id)

    seed = spec.seed if spec.seed is not None else random.randint(1, 2_147_483_647)
    full_prompt = compose_prompt(spec)

    if cfg.ai_image.backend == "comfyui":
        files = _generate_via_comfyui(spec, full_prompt, seed, output_dir, cfg)
        backend_used = "comfyui"
    else:
        files = _generate_via_diffusers(spec, model_id, full_prompt, seed, output_dir, cfg)
        backend_used = "diffusers"

    processed: list[Path] = []
    for fp in files:
        cur = fp
        if spec.remove_bg or spec.upscale:
            cur, _ = clean_image(
                cur,
                remove_bg=spec.remove_bg,
                upscale=2.0 if spec.upscale else None,
                output_dir=output_dir,
                settings=cfg,
            )
        if spec.overlay is not None:
            cur = overlay_text(cur, spec.overlay, output_dir=output_dir, settings=cfg)
        processed.append(cur)

    return {
        "files": processed,
        "backend": backend_used,
        "model": {"name": model_id, "seed": seed, "prompt": full_prompt},
    }
