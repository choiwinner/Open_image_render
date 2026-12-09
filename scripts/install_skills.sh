#!/usr/bin/env bash
# OpenCode 전역 스킬 경로(~/.config/opencode/skills)로 보고서 비주얼 스킬 11종을 설치한다.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SRC_DIR="${REPO_ROOT}/.opencode/skills"
TARGET_DIR="${1:-${HOME}/.config/opencode/skills}"

mkdir -p "${TARGET_DIR}"

count=0
for skill_path in "${SRC_DIR}"/*; do
  [ -d "${skill_path}" ] || continue
  skill_name="$(basename "${skill_path}")"
  rm -rf "${TARGET_DIR:?}/${skill_name}"
  cp -R "${skill_path}" "${TARGET_DIR}/${skill_name}"
  echo "[설치 완료] ${skill_name} -> ${TARGET_DIR}/${skill_name}"
  count=$((count + 1))
done

echo ""
echo "총 ${count}개 OpenCode 스킬을 설치했습니다."
echo "참고: 프로젝트 루트(${REPO_ROOT})에서 'uv sync'가 완료되어 있어야 vizkit CLI가 동작합니다."
