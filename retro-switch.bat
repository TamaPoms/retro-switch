@echo off
rem Retro Switch: the PC app. Double-click this file.
rem It installs PySide6 the first time (app/retro_switch.py's window). The older windows (tools/switch/gui_material.py, gui.py) stay
rem for their tools.
cd /d "%~dp0"
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY where py >nul 2>nul && set "PY=py -3"
if not defined PY goto nopython
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>nul || goto nopython
%PY% -c "import PySide6" >nul 2>nul && goto app
echo Installation de l'interface de Retro Switch (PySide6), la premiere fois seulement...
%PY% -m pip install --user --disable-pip-version-check PySide6 pillow
%PY% -c "import PySide6" >nul 2>nul && goto app
echo PySide6 n'a pas pu etre installe : verifiez la connexion, puis relancez ce fichier.
pause
exit /b

:app
set "PYW="
rem (pythonw beside the same python: no console window)
for /f "delims=" %%i in ('%PY% -c "import os, sys; p = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe'); print(p if os.path.isfile(p) else '')"') do set "PYW=%%i"
if defined PYW (start "" "%PYW%" app\retro_switch.py & exit /b)
start "" %PY% app\retro_switch.py
exit /b

:nopython
echo Python 3.10 ou plus recent est introuvable.
echo Installez-le depuis https://www.python.org/downloads/ (cochez "Add python.exe to PATH") puis rouvrez ce fichier.
start "" https://www.python.org/downloads/
pause
