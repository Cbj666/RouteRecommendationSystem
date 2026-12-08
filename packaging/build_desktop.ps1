# 武汉慢跑适宜性与路线推荐系统 — Windows 桌面端一键构建脚本
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$Spec = Join-Path $Root 'packaging\wuhan_running.spec'
$DistRoot = Join-Path $Root 'dist'
$WorkDir = Join-Path $DistRoot '_pyinstaller_work'
$OutDir = Join-Path $DistRoot 'WuhanRunning'

if (-not (Test-Path $Python)) {
    throw "未找到虚拟环境 Python: $Python"
}

Write-Host '[1/4] 检查 PyInstaller 与 pywebview 依赖...' -ForegroundColor Cyan
& $Python -c "import importlib.metadata as m, PyInstaller, webview; print('PyInstaller', PyInstaller.__version__, '| pywebview', m.version('pywebview'))"
if ($LASTEXITCODE -ne 0) {
    throw '请先在 .venv 安装 pyinstaller 与 pywebview'
}

Write-Host '[2/4] 构建前端静态产物 (VITE_USE_MOCK=0)...' -ForegroundColor Cyan
$env:VITE_USE_MOCK = '0'
Push-Location (Join-Path $Root 'frontend\app')
try {
    npm run build
    if ($LASTEXITCODE -ne 0) { throw '前端 npm run build 失败' }
} finally {
    Pop-Location
}

Write-Host '[3/4] 执行 PyInstaller 打包 (--onedir)...' -ForegroundColor Cyan
& $Python -m PyInstaller --noconfirm --clean --distpath $DistRoot --workpath $WorkDir $Spec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller 打包失败' }

Write-Host '[4/4] 写入 .env.example 与使用说明...' -ForegroundColor Cyan
$EnvTarget = Join-Path $OutDir '.env'
if (Test-Path $EnvTarget) {
    Remove-Item $EnvTarget -Force
}

$EnvExample = @"
# 可选：高德 Web 服务 API Key（仅用于顶部“在线地点搜索”框）
# 如需启用在线搜索，请将本文件重命名为 .env 并填入你自己的 Key。
# 不配置本文件时，底图、路网评分、环线/单行线推荐与热点地图均可完全离线使用。
GAODE_KEY=
"@
[System.IO.File]::WriteAllText((Join-Path $OutDir '.env.example'), $EnvExample, [System.Text.UTF8Encoding]::new($false))

$ReadmeText = @"
武汉慢跑适宜性与路线推荐系统（Windows 绿色免安装版）
========================================================

1. 运行方式（重要）
   请将本文件夹放在纯英文路径下（例如 D:\WuhanRunning），再双击 WuhanRunning.exe 启动。
   （注意：若所在路径包含中文字符，Windows 可能弹出 0xc0000142 无法启动。）
   启动后会先显示“正在加载武汉 9.1 万段路网与评分数据…”过渡页，约 3-5 秒后自动进入主界面。

2. 离线与在线功能说明
   - 底图渲染、路网适宜性评分、环线/单行线推荐、热点网格分析、运动场馆与公厕图层均已内置，无需联网即可使用。
   - 顶部“在线地点搜索”依赖高德 Web 服务：如需启用，请将本目录中的 .env.example 复制或重命名为 .env，并填入你的 GAODE_KEY=xxx 后重启程序。

3. 日志与排查
   程序启动与运行日志会写入同级目录下的 app.log。
   如需做命令行接口自检，可在纯英文路径终端执行：WuhanRunning.exe --smoke-test
"@
[System.IO.File]::WriteAllText((Join-Path $OutDir '使用说明.txt'), $ReadmeText, [System.Text.UTF8Encoding]::new($false))

$TotalBytes = (Get-ChildItem $OutDir -Recurse -File | Measure-Object -Property Length -Sum).Sum
$TotalMB = [math]::Round($TotalBytes / 1MB, 2)
Write-Host "打包完成：$OutDir (总计 $TotalMB MB)" -ForegroundColor Green
