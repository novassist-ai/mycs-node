#Requires -Version 5.1
# The launcher for the :dev channel. vpnb.ps1 in the same directory does the work.
$env:VPNB_DEFAULT_TAG = "dev"
try {
    & (Join-Path $PSScriptRoot "vpnb.ps1") @args
} finally {
    Remove-Item Env:VPNB_DEFAULT_TAG -ErrorAction SilentlyContinue
}
exit $LASTEXITCODE
