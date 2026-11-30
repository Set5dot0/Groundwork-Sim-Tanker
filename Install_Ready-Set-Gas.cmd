@echo off
setlocal
set "ReadySetGasPowerShell=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if defined PROCESSOR_ARCHITEW6432 set "ReadySetGasPowerShell=%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe"
"%ReadySetGasPowerShell%" -NoLogo -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0Manage_Ready-Set-Gas.ps1" -Action Install
set "ReadySetGasStatus=%ERRORLEVEL%"
pause
exit /b %ReadySetGasStatus%
