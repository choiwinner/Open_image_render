"""스키마 레지스트리 및 한국어 검증 오류 포매터."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, ValidationError

from vizkit.schemas.specs import (
    AIImageSpec,
    BlenderSpec,
    ChartSpec,
    DiagramSpec,
    InfographicSpec,
    PptxSpec,
    ScheduleSpec,
    TableSpec,
    ThreeSpec,
    WeeklyReportSpec,
)

SCHEMA_REGISTRY: dict[str, type[BaseModel]] = {
    "table": TableSpec,
    "chart": ChartSpec,
    "schedule": ScheduleSpec,
    "diagram": DiagramSpec,
    "infographic": InfographicSpec,
    "ai_image": AIImageSpec,
    "blender": BlenderSpec,
    "three": ThreeSpec,
    "pptx": PptxSpec,
    "weekly_report": WeeklyReportSpec,
}


def get_schema_json(name: str) -> str:
    """지정한 비주얼 유형의 JSON Schema 문자열을 반환한다."""
    key = name.strip().lower()
    if key not in SCHEMA_REGISTRY:
        valid = ", ".join(sorted(SCHEMA_REGISTRY))
        raise KeyError(f"알 수 없는 스키마 이름입니다: '{name}'. 사용 가능: {valid}")
    schema = SCHEMA_REGISTRY[key].model_json_schema()
    return json.dumps(schema, ensure_ascii=False, indent=2)


def format_validation_error_ko(exc: ValidationError) -> str:
    """Pydantic ValidationError를 오픈소스 LLM과 사용자가 이해하기 쉬운 한국어 메시지로 변환한다."""
    lines = ["명세(JSON) 검증에 실패했습니다. 아래 항목을 수정해 주세요:"]
    for err in exc.errors():
        loc = ".".join(str(p) for p in err.get("loc", ())) or "(루트)"
        err_type = err.get("type", "")
        msg = err.get("msg", "")
        if err_type == "missing":
            ko = f"- 필드 `{loc}` 이(가) 누락되었습니다. 필수 값을 입력해 주세요."
        elif "literal_error" in err_type:
            ctx = err.get("ctx", {})
            expected = ctx.get("expected", "")
            ko = f"- 필드 `{loc}` 값이 허용 목록({expected})에 없습니다."
        elif "int_parsing" in err_type or "float_parsing" in err_type:
            ko = f"- 필드 `{loc}` 은(는) 숫자여야 합니다. ({msg})"
        elif "too_short" in err_type:
            ko = f"- 필드 `{loc}` 항목이 비어 있습니다. 최소 1개 이상 입력해 주세요."
        else:
            ko = f"- 필드 `{loc}` 오류: {msg}"
        lines.append(ko)
    return "\n".join(lines)


def validate_spec(name: str, data: dict[str, Any]) -> BaseModel:
    """딕셔너리를 지정 스키마로 검증해 모델 인스턴스를 반환한다."""
    key = name.strip().lower()
    model_cls = SCHEMA_REGISTRY[key]
    return model_cls.model_validate(data)
