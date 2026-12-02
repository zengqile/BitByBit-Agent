# 一键启动 v1-memory：后端 :8001 + 前端 :5174
# 第一次跑会自动建 .venv、装依赖；之后是秒开。
$ErrorActionPreference = "Stop"

$here = $PSScriptRoot
$venv = Join-Path $here ".venv"
$py = Join-Path $venv "Scripts\python.exe"
$fe = Join-Path $here "frontend"
$api = "http://127.0.0.1:8001"
$web = "http://127.0.0.1:5174"

if (-not (Test-Path $py)) {
  Write-Host "==> 创建虚拟环境 .venv" -ForegroundColor Cyan
  python -m venv $venv
  & $py -m pip install --disable-pip-version-check -q -r (Join-Path $here "backend\requirements.txt")
}

if (-not (Test-Path (Join-Path $fe "node_modules"))) {
  Write-Host "==> 安装前端依赖" -ForegroundColor Cyan
  Push-Location $fe
  npm install --no-audit --no-fund
  Pop-Location
}

Write-Host "==> 启动后端 $api" -ForegroundColor Green
Start-Process -FilePath $py `
  -ArgumentList "-m", "uvicorn", "main:app", "--reload", "--port", "8001" `
  -WorkingDirectory (Join-Path $here "backend")

Write-Host "==> 启动前端 $web" -ForegroundColor Green
Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" -WorkingDirectory $fe

# 等两边都真的能访问了再开浏览器（冷启动可能要十几秒，别抢跑）
function Wait-Http([string]$url, [int]$tries = 80) {
  for ($i = 0; $i -lt $tries; $i++) {
    try {
      Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 1 | Out-Null
      return $true
    } catch {
      Start-Sleep -Milliseconds 500
    }
  }
  return $false
}

if (Wait-Http "$api/api/health") { Write-Host "==> 后端就绪" -ForegroundColor Green }

if (Wait-Http $web) {
  Write-Host "==> 前端就绪，正在打开 $web" -ForegroundColor Green
  Start-Process $web
} else {
  Write-Host "==> 前端没起来：看上面新开的窗口里 vite 的报错（端口被占？）" -ForegroundColor Yellow
}

