# OpenCode 전역 스킬 경로(~/.config/opencode/skills)로 보고서 비주얼 스킬 12종을 복사 설치한다.
# 다른 폴더에서도 OpenCode가 vizkit CLI를 실행할 수 있도록 -InstallTool 옵션으로 전역 CLI 등록도 지원한다.
param(
    [string]$TargetDir = (Join-Path $HOME ".config\opencode\skills"),
    [switch]$InstallTool
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$SourceDir = Join-Path $RepoRoot ".opencode\skills"

if (-not (Test-Path $SourceDir)) {
    throw "스킬 소스 폴더를 찾을 수 없습니다: $SourceDir"
}

New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null

$skills = Get-ChildItem -Path $SourceDir -Directory
foreach ($skill in $skills) {
    $dest = Join-Path $TargetDir $skill.Name
    if (Test-Path $dest) {
        Remove-Item -Recurse -Force $dest
    }
    Copy-Item -Recurse -Force $skill.FullName $dest
    Write-Host "[설치 완료] $($skill.Name) -> $dest"
}

if ($InstallTool) {
    Write-Host ""
    Write-Host "[엔진 전역 등록] uv tool install --editable $RepoRoot ..."
    uv tool install --editable $RepoRoot
    if ($LASTEXITCODE -ne 0) {
        throw "vizkit 전역 도구 설치(uv tool install)에 실패했습니다."
    }
    Write-Host "[엔진 등록 완료] 이제 어느 폴더에서나 'vizkit ...' 명령을 실행할 수 있습니다."
}

Write-Host ""
Write-Host "총 $($skills.Count)개 OpenCode 스킬을 설치했습니다."
Write-Host "주의: 스킬(SKILL.md)은 지침서이며 실제 렌더링은 Python 엔진(vizkit)이 수행합니다."
if (-not $InstallTool) {
    Write-Host "  - 프로젝트 폴더($RepoRoot) 안에서 OpenCode 실행: 'uv sync' 후 바로 사용 가능"
    Write-Host "  - 다른 작업 폴더에서도 전역 사용하려면 '-InstallTool' 옵션을 붙여 실행하거나 아래 명령을 실행하세요:"
    Write-Host "    uv tool install --editable `"$RepoRoot`""
}
