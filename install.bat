@echo off
REM Zep Memory Assistant - Dependency Installation Script
REM This script installs all required Python dependencies

echo ========================================
echo Zep Memory Assistant - Installation
echo ========================================
echo.

REM Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.12+ from https://www.python.org/downloads/
    pause
    exit /b 1
)

echo Python found:
python --version
echo.

REM Check if pip is available
pip --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: pip is not available
    pause
    exit /b 1
)

echo pip found:
pip --version
echo.

echo Installing dependencies from requirements.txt...
echo.
pip install -r requirements.txt

if %errorlevel% neq 0 (
    echo.
    echo ERROR: Installation failed
    echo Please check the error messages above
    pause
    exit /b 1
)

echo.
echo ========================================
echo Installation completed successfully!
echo ========================================
echo.
echo Next steps:
echo 1. Install Ollama from https://ollama.com/download
echo 2. Run: ollama pull qwen3:4b
echo 3. Get Zep API key from https://www.getzep.com/
echo 4. Run the app: streamlit run app.py
echo.
pause