@echo off
REM Windows launcher: runs sim/run_gazebo.sh inside WSL (Ubuntu 24.04 with Gazebo Harmonic).
REM   sim\run_gazebo.cmd                 (double-click, or from PowerShell / cmd)
REM   sim\run_gazebo.cmd --speed 20      (options are passed to software/run.py)
REM Set AUTODNA_WSL_DISTRO to use a different distro than "Ubuntu".
if "%AUTODNA_WSL_DISTRO%"=="" set AUTODNA_WSL_DISTRO=Ubuntu
wsl -d %AUTODNA_WSL_DISTRO% --cd "%~dp0.." -- bash sim/run_gazebo.sh %*
if errorlevel 1 pause
