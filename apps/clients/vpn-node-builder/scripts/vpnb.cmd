@echo off
setlocal EnableDelayedExpansion
rem vpnb-dev.cmd sets the tag for the :dev channel.
if not defined VPNB_DEFAULT_TAG set "VPNB_DEFAULT_TAG=latest"
set "REGISTRY_IMAGE=ghcr.io/novassist-ai/vpn-node-builder"
if not defined VPNB_IMAGE (
  if defined VPN_NODE_BUILDER_IMAGE (
    set "VPNB_IMAGE=%VPN_NODE_BUILDER_IMAGE%"
  ) else (
    set "VPNB_IMAGE=%REGISTRY_IMAGE%:%VPNB_DEFAULT_TAG%"
  )
)
where docker >nul 2>&1
if errorlevel 1 (
  echo ERROR: Docker is required but was not found on PATH.
  echo Install Docker Desktop: https://docs.docker.com/get-docker/
  exit /b 1
)
if /I "%~1"=="pull" (
  echo Pulling %VPNB_IMAGE%...
  docker pull %VPNB_IMAGE%
  exit /b %ERRORLEVEL%
)
if /I "%~1"=="update" (
  echo Updating %VPNB_IMAGE%...
  docker image inspect %VPNB_IMAGE% >nul 2>&1
  if not errorlevel 1 (
    docker rmi -f %VPNB_IMAGE% >nul 2>&1
  )
  echo Pulling %VPNB_IMAGE%...
  docker pull %VPNB_IMAGE%
  exit /b %ERRORLEVEL%
)
if /I "%~1"=="--version" goto :show_version
if /I "%~1"=="-V" goto :show_version
docker image inspect %VPNB_IMAGE% >nul 2>&1
if errorlevel 1 (
  echo Image '%VPNB_IMAGE%' not found locally; pulling...
  docker pull %VPNB_IMAGE%
  if errorlevel 1 exit /b %ERRORLEVEL%
)
if not defined VPNB_WORKSPACE_NAME (
  for %%I in ("%CD%") do set "VPNB_WORKSPACE_NAME=%%~nxI"
)
rem A container cannot use the clipboard of Windows. Thus, vpnb writes a text to copy to a
rem shared directory of this user, and a hidden PowerShell copies the text and deletes the
rem file. It stops when this script ends. vpnb.ps1 uses the same command.
set "CLIPBOARD_ARGS="
set "VPNB_CLIPBOARD_OWNER="
set "VPNB_CLIPBOARD_DIR=%TEMP%\vpnb-%RANDOM%%RANDOM%%RANDOM%"
where powershell >nul 2>&1
if errorlevel 1 set "VPNB_CLIPBOARD_DIR="
if defined VPNB_CLIPBOARD_DIR mkdir "%VPNB_CLIPBOARD_DIR%" >nul 2>&1 || set "VPNB_CLIPBOARD_DIR="
if defined VPNB_CLIPBOARD_DIR set CLIPBOARD_ARGS=-e VPNB_CLIPBOARD_REQUEST=/run/vpnb-open/clipboard -v "%VPNB_CLIPBOARD_DIR%:/run/vpnb-open"
rem The modules of PowerShell 7 do not operate in Windows PowerShell.
set "PSModulePath="
if defined VPNB_CLIPBOARD_DIR start "" /min powershell -NoProfile -NonInteractive -STA -WindowStyle Hidden -Command "$d = $env:VPNB_CLIPBOARD_DIR; $f = Join-Path $d 'clipboard'; $p = $env:VPNB_CLIPBOARD_OWNER; if (-not $p) { $p = (Get-CimInstance Win32_Process -Filter ('ProcessId=' + $PID)).ParentProcessId }; while ((Test-Path -LiteralPath $d) -and (Get-Process -Id $p -ErrorAction SilentlyContinue)) { if (Test-Path -LiteralPath $f) { try { Set-Clipboard -Value ([IO.File]::ReadAllText($f)) -ErrorAction Stop; Remove-Item -LiteralPath $f } catch { } }; Start-Sleep -Milliseconds 300 }; Remove-Item -LiteralPath $d -Recurse -Force -ErrorAction SilentlyContinue"
docker run --privileged --rm -it -p 4495:4495 -p 4495:4495/udp -e VPNB_WORKSPACE_NAME=%VPNB_WORKSPACE_NAME% -v "%CD%:/work" -w /work %CLIPBOARD_ARGS% %VPNB_IMAGE% %*
set "CODE=%ERRORLEVEL%"
if defined VPNB_CLIPBOARD_DIR rmdir /s /q "%VPNB_CLIPBOARD_DIR%" >nul 2>&1
endlocal & exit /b %CODE%

:show_version
docker image inspect %VPNB_IMAGE% >nul 2>&1
if errorlevel 1 (
  echo Image '%VPNB_IMAGE%' not found locally; pulling...
  docker pull %VPNB_IMAGE%
  if errorlevel 1 exit /b %ERRORLEVEL%
)
if defined VPNB_LAUNCHER_VERSION (
  set "LAUNCHER_VER=%VPNB_LAUNCHER_VERSION%"
) else (
  set "LAUNCHER_VER=unknown"
)
set "IMAGE_VER="
for /f "usebackq delims=" %%V in (`docker image inspect %VPNB_IMAGE% --format "{{index .Config.Labels \"org.opencontainers.image.version\"}}" 2^>nul`) do set "IMAGE_VER=%%V"
if "!IMAGE_VER!"=="" (
  for /f "usebackq tokens=1* delims==" %%A in (`docker image inspect %VPNB_IMAGE% --format "{{range .Config.Env}}{{println .}}{{end}}" 2^>nul ^| findstr /B "version="`) do set "IMAGE_VER=%%B"
)
if "!IMAGE_VER!"=="" set "IMAGE_VER=unknown"
echo launcher !LAUNCHER_VER!
echo image    !IMAGE_VER! ^(%VPNB_IMAGE%^)
endlocal
exit /b 0
