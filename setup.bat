@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "PYTHON_BIN="
where py >nul 2>nul
if not errorlevel 1 (
    py -3 --version >nul 2>nul

    if not errorlevel 1 set "PYTHON_BIN=py -3"

)

if not defined PYTHON_BIN (
    where python >nul 2>nul
    if not errorlevel 1 set "PYTHON_BIN=python"
)
if not defined PYTHON_BIN (
    echo [ERROR] Python was not found. Install Python 3.10 and add it to PATH.
    exit /b 1
)

echo [1/4] Checking Python...
%PYTHON_BIN% --version

for /f %%i in ('%PYTHON_BIN% -c "import sys; print(str(sys.version_info[0]) + '.' + str(sys.version_info[1]))"') do set "PYTHON_MM=%%i"

if not defined PYTHON_MM (

    echo [ERROR] Failed to detect Python major/minor version.

    exit /b 1

)

%PYTHON_BIN% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"

if errorlevel 1 (

    echo [ERROR] Python 3.10+ is required. Found %PYTHON_MM%.

    exit /b 1
)

echo [2/4] Creating local virtual environment...
%PYTHON_BIN% -m venv .venv
if errorlevel 1 exit /b 1

if not exist "01_invoice" mkdir "01_invoice"


echo [3/4] Installing Python dependencies...
.venv\Scripts\python.exe -m pip install --upgrade pip

if errorlevel 1 exit /b 1

.venv\Scripts\python.exe -m pip install -e .

if errorlevel 1 exit /b 1


echo [4/4] Verifying install...
.venv\Scripts\python.exe -c "from src.config import setup_platform; setup_platform(); import PIL, cv2, numpy, zxingcpp; from pyzbar.pyzbar import decode; print('Dependency check passed')"
if errorlevel 1 exit /b 1
.venv\Scripts\python.exe -m src --help >nul
if errorlevel 1 exit /b 1
echo CLI check passed: invoice-qr
echo.

echo [OK] Setup complete.

echo [INFO] Put invoice images into: 01_invoice\


echo [INFO] Double-click: start.bat

echo [INFO] Manual run : .venv\Scripts\python.exe -m src scan "D:\invoices"

exit /b 0
