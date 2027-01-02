#Requires -Version 5.1
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$NbArgs
)

$RegistryImage = if ($env:VPNB_REGISTRY_IMAGE) { $env:VPNB_REGISTRY_IMAGE }
                 else { "ghcr.io/novassist-ai/vpn-node-builder" }

# vpnb-dev.ps1 sets the tag for the :dev channel.
$DefaultTag = if ($env:VPNB_DEFAULT_TAG) { $env:VPNB_DEFAULT_TAG } else { "latest" }

$Image = if ($env:VPNB_IMAGE) { $env:VPNB_IMAGE }
         elseif ($env:VPN_NODE_BUILDER_IMAGE) { $env:VPN_NODE_BUILDER_IMAGE }
         else { "${RegistryImage}:${DefaultTag}" }

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error "Docker is required but was not found on PATH. Install Docker Desktop."
    exit 1
}

function Ensure-Image {
    & docker image inspect $Image 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { return }
    Write-Host "Image '${Image}' not found locally; pulling..."
    & docker pull $Image
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

function Show-Version {
    Ensure-Image
    $launcherVer = if ($env:VPNB_LAUNCHER_VERSION) { $env:VPNB_LAUNCHER_VERSION } else { "unknown" }
    $imageVer = (& docker image inspect $Image --format '{{index .Config.Labels "org.opencontainers.image.version"}}' 2>$null)
    if (-not $imageVer) {
        $imageVer = (& docker image inspect $Image --format '{{range .Config.Env}}{{println .}}{{end}}' 2>$null |
            Where-Object { $_ -like 'version=*' } |
            Select-Object -First 1)
        if ($imageVer) { $imageVer = $imageVer.Substring('version='.Length) }
    }
    if (-not $imageVer) { $imageVer = "unknown" }
    Write-Output "launcher $launcherVer"
    Write-Output "image    $imageVer ($Image)"
}

if ($NbArgs.Count -ge 1 -and $NbArgs[0] -eq "pull") {
    Write-Host "Pulling ${Image}..."
    & docker pull $Image
    exit $LASTEXITCODE
}

if ($NbArgs.Count -ge 1 -and $NbArgs[0] -eq "update") {
    Write-Host "Updating ${Image}..."
    & docker image inspect $Image 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
        & docker rmi -f $Image | Out-Null
    }
    Write-Host "Pulling ${Image}..."
    & docker pull $Image
    exit $LASTEXITCODE
}

if ($NbArgs.Count -ge 1 -and ($NbArgs[0] -eq "--version" -or $NbArgs[0] -eq "-V")) {
    Show-Version
    exit 0
}

Ensure-Image

# Host directory name so the in-container CLI can derive a stable workspace name.
$WorkspaceName = if ($env:VPNB_WORKSPACE_NAME) { $env:VPNB_WORKSPACE_NAME }
                 else { Split-Path -Leaf (Get-Location).Path }

# A container cannot use the clipboard of Windows. Thus, vpnb writes a text to copy to a
# shared directory of this user, and a hidden PowerShell copies the text and deletes the
# file. It stops when this script ends. vpnb.cmd uses the same command.
$Watcher = @'
$d = $env:VPNB_CLIPBOARD_DIR; $f = Join-Path $d 'clipboard'; $p = $env:VPNB_CLIPBOARD_OWNER; if (-not $p) { $p = (Get-CimInstance Win32_Process -Filter ('ProcessId=' + $PID)).ParentProcessId }; while ((Test-Path -LiteralPath $d) -and (Get-Process -Id $p -ErrorAction SilentlyContinue)) { if (Test-Path -LiteralPath $f) { try { Set-Clipboard -Value ([IO.File]::ReadAllText($f)) -ErrorAction Stop; Remove-Item -LiteralPath $f } catch { } }; Start-Sleep -Milliseconds 300 }; Remove-Item -LiteralPath $d -Recurse -Force -ErrorAction SilentlyContinue
'@

$ClipboardDir = ""
$clipboardArgs = @()
if (Get-Command powershell.exe -ErrorAction SilentlyContinue) {
    $modulePath = $env:PSModulePath
    try {
        $ClipboardDir = Join-Path ([IO.Path]::GetTempPath()) ("vpnb-" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $ClipboardDir -ErrorAction Stop | Out-Null
        $env:VPNB_CLIPBOARD_DIR = $ClipboardDir
        $env:VPNB_CLIPBOARD_OWNER = $PID
        # The modules of PowerShell 7 do not operate in Windows PowerShell.
        $env:PSModulePath = $null
        Start-Process powershell.exe -WindowStyle Hidden -ErrorAction Stop -ArgumentList @(
            "-NoProfile", "-NonInteractive", "-STA", "-Command", "`"$Watcher`""
        )
        $clipboardArgs = @(
            "-e", "VPNB_CLIPBOARD_REQUEST=/run/vpnb-open/clipboard",
            "-v", "${ClipboardDir}:/run/vpnb-open"
        )
    } catch {
        # vpnb also operates without the clipboard.
        Write-Verbose "No clipboard: $_"
    } finally {
        $env:PSModulePath = $modulePath
        Remove-Item Env:VPNB_CLIPBOARD_DIR, Env:VPNB_CLIPBOARD_OWNER -ErrorAction SilentlyContinue
    }
}

$dockerArgs = @(
    "run", "--privileged", "--rm", "-it",
    "-p", "4495:4495", "-p", "4495:4495/udp",
    "-e", "VPNB_WORKSPACE_NAME=${WorkspaceName}",
    "-v", "${PWD}:/work",
    "-w", "/work"
) + $clipboardArgs + @($Image) + $NbArgs

$code = 1
try {
    & docker @dockerArgs
    $code = $LASTEXITCODE
} finally {
    if ($ClipboardDir) {
        Remove-Item -LiteralPath $ClipboardDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
exit $code
