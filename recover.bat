@echo off
setlocal
title Ransomware JPEG Recovery
set PY=python
where py >nul 2>nul && set PY=py
%PY% -c "import numpy" 2>nul || %PY% -m pip install --quiet numpy
if "%~1"=="" (
  echo Drag a folder with encrypted files onto this file,
  set /p TARGET=or paste the folder path here and press Enter: 
) else (
  set "TARGET=%~1"
)
%PY% "%~dp0recover.py" "%TARGET%"
pause
