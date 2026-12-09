"""스키마 검증, 테마 로딩, 날짜/공휴일 계산, OpenCode 스킬 규격 검증 단위 테스트."""

from __future__ import annotations

import re
from datetime import date

import pytest
import yaml
from pydantic import ValidationError

from vizkit.config import PROJECT_ROOT
from vizkit.renderers.schedule import (
    get_kr_holidays,
    iso_week_label,
    resolve_effective_status,
)
from vizkit.schemas import SCHEMA_REGISTRY, format_validation_error_ko, get_schema_json
from vizkit.schemas.specs import ScheduleTask, TableSpec
from vizkit.theme.icons.catalog import get_icon_svg, search_icons
from vizkit.theme.loader import list_available_themes, load_theme

SKILL_NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def test_all_schemas_export_valid_json() -> None:
    """등록된 모든 스키마가 JSON Schema를 정상 출력해야 한다."""
    for name in SCHEMA_REGISTRY:
        raw = get_schema_json(name)
        assert '"properties"' in raw


def test_korean_validation_error_message() -> None:
    """필수 필드 누락 시 한국어 수정 안내가 생성되어야 한다."""
    with pytest.raises(ValidationError) as exc_info:
        TableSpec.model_validate({"preset": "compliance_status"})
    msg = format_validation_error_ko(exc_info.value)
    assert "title" in msg
    assert "누락" in msg


def test_themes_and_icons_loaded() -> None:
    """기본 테마 3종과 한글 아이콘 키워드 검색이 동작해야 한다."""
    themes = list_available_themes()
    assert {"compliance", "corporate", "dark"}.issubset(set(themes))
    th = load_theme("compliance")
    assert th.colors.primary == "#1F3A5F"
    assert "--color-primary" in th.css_variables()

    matches = search_icons("보안")
    assert len(matches) >= 1
    assert matches[0]["name"] == "shield"
    svg = get_icon_svg("법규")
    assert "<svg" in svg and "</svg>" in svg


def test_schedule_holidays_iso_week_and_delay_detection() -> None:
    """대한민국 공휴일, ISO 주차, 기한 경과 지연 자동 감지를 검증한다."""
    hols = get_kr_holidays({2026})
    assert date(2026, 12, 25) in hols  # 성탄절
    assert date(2026, 1, 1) in hols    # 신정
    assert iso_week_label(date(2026, 12, 9)).startswith("W")

    late_task = ScheduleTask(
        name="지연 작업",
        start="2026-12-01",
        end="2026-12-05",
        progress=50,
        status="normal",
    )
    assert resolve_effective_status(late_task, date(2026, 12, 9), highlight_delayed=True) == "delayed"

    done_task = ScheduleTask(
        name="완료 작업",
        start="2026-12-01",
        end="2026-12-05",
        progress=100,
        status="normal",
    )
    assert resolve_effective_status(done_task, date(2026, 12, 9), highlight_delayed=True) == "done"


def test_opencode_skills_frontmatter_and_length() -> None:
    """11개 OpenCode 스킬의 프론트매터 규격(name, description) 및 길이(200줄 이하)를 검증한다."""
    skills_dir = PROJECT_ROOT / ".opencode" / "skills"
    skill_files = sorted(skills_dir.glob("*/SKILL.md"))
    assert len(skill_files) == 11

    for sf in skill_files:
        text = sf.read_text(encoding="utf-8")
        lines = text.splitlines()
        assert len(lines) <= 200, f"{sf} 본문이 200줄을 초과했습니다({len(lines)}줄)"
        assert lines[0].strip() == "---"
        end_idx = lines.index("---", 1)
        fm = yaml.safe_load("\n".join(lines[1:end_idx]))
        assert isinstance(fm, dict)
        assert SKILL_NAME_RE.match(fm["name"]), f"잘못된 스킬 이름: {fm['name']}"
        assert fm["name"] == sf.parent.name
        assert len(fm["description"]) >= 20
        assert fm.get("compatibility") == "opencode"
