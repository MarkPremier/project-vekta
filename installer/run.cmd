@echo off
rem Project Vekta, Windows release folder (scripts\run.cmd): the first run in a console. Asks one question, "Where
rem is your game?" (a folder, a .pkg or an .iso; tools\release\oneq.py), shows what it found, then on Install makes
rem the copy ready, lifts the game's code and compiles the port here with the bundled toolchain, with one progress
rem bar (tools\release\firstrun.py). Run it again after moving your files; a stopped run resumes. Only the official
rem RPCS3 is downloaded when your copy needs it (the question says so first), and NVIDIA DLSS if you accept its
rem licence when asked (only on a PC with an NVIDIA driver; run.cmd --dlss accept or --dlss decline changes the
rem answer later). The log is in work\logs\.
setlocal
cd /d "%~dp0.."
set "PY=%~dp0..\work\toolchain-cache\python\python.exe"
if not exist "%PY%" (
  echo The bundled Python is missing: %PY%
  echo Unpack or install the whole release again, keeping its folders.
  pause
  exit /b 2
)
"%PY%" "%~dp0..\tools\release\firstrun.py" --interactive --root "%~dp0.." %*
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
