#Requires -Version 5.1
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

Write-Host "=== GochamazeVox セットアップ ===" -ForegroundColor Cyan
Write-Host "リポジトリ: $RepoRoot"

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Error "uv が見つかりません。uv をインストールしてから再実行してください。"
}
if (-not (Get-Command corepack -ErrorAction SilentlyContinue)) {
    Write-Error "corepack (Node.js) が見つかりません。Node.js 22+ をインストールしてから再実行してください。"
}

Write-Host "[1/3] バックエンド Python 環境を同期中 (uv sync)..." -ForegroundColor Yellow
Push-Location (Join-Path $RepoRoot "backend")
try {
    uv sync --extra dev --python 3.12
} finally {
    Pop-Location
}

Write-Host "[2/3] フロントエンド依存関係をインストール中 (corepack pnpm install)..." -ForegroundColor Yellow
Push-Location $RepoRoot
try {
    corepack pnpm install
    Write-Host "[3/3] フロントエンドをビルド中 (corepack pnpm build:frontend)..." -ForegroundColor Yellow
    corepack pnpm build:frontend
} finally {
    Pop-Location
}

Write-Host "セットアップが完了しました。scripts\start.bat または scripts\start.ps1 で起動できます。" -ForegroundColor Green
