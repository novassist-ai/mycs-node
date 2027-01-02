@echo off
rem The launcher for the :dev channel. vpnb.cmd in the same directory does the work.
setlocal
set "VPNB_DEFAULT_TAG=dev"
call "%~dp0vpnb.cmd" %*
exit /b %ERRORLEVEL%
