@echo off
setlocal
pushd "%~dp0" || exit /b 1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Xinxin-Local.ps1" -AgentMode -NoGateway %*
set "code=%errorlevel%"
popd
if not "%code%"=="0" pause
exit /b %code%
