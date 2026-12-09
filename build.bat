@echo off
setlocal EnableExtensions
pushd "%~dp0" || exit /b 1

where py >nul 2>&1
if errorlevel 1 (
    set "PYTHON_COMMAND=python"
) else (
    set "PYTHON_COMMAND=py -3.12-64"
)

%PYTHON_COMMAND% -c "import platform, struct, sys; sys.exit(not (platform.system() == 'Windows' and sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8))"
if errorlevel 1 (
    echo Instale o Python 3.12 de 64 bits para compilar o JPG Selector.
    goto :failure
)

if not exist ".venv\Scripts\python.exe" %PYTHON_COMMAND% -m venv ".venv"
if errorlevel 1 goto :failure
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :failure
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto :failure

".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --noupx ^
    --name "JPG Selector" --icon "jpg_selector\resources\app.ico" ^
    --add-data "jpg_selector\resources:jpg_selector/resources" ^
    --collect-data qfluentwidgets main.py
if errorlevel 1 goto :failure

echo.
echo Executavel gerado em "%CD%\dist\JPG Selector.exe".
popd
exit /b 0

:failure
echo.
echo A compilacao falhou. Consulte as mensagens acima.
popd
exit /b 1
