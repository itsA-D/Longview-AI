#!/bin/bash
# Zep Memory Assistant - Dependency Installation Script
# This script installs all required Python dependencies

echo "========================================"
echo "Zep Memory Assistant - Installation"
echo "========================================"
echo ""

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 is not installed"
    echo "Please install Python 3.12+ from https://www.python.org/downloads/"
    exit 1
fi

echo "Python found:"
python3 --version
echo ""

# Check if pip is available
if ! command -v pip3 &> /dev/null; then
    echo "ERROR: pip3 is not available"
    exit 1
fi

echo "pip found:"
pip3 --version
echo ""

echo "Installing dependencies from requirements.txt..."
echo ""
pip3 install -r requirements.txt

if [ $? -ne 0 ]; then
    echo ""
    echo "ERROR: Installation failed"
    echo "Please check the error messages above"
    exit 1
fi

echo ""
echo "========================================"
echo "Installation completed successfully!"
echo "========================================"
echo ""
echo "Next steps:"
echo "1. Install Ollama: curl -fsSL https://ollama.com/install.sh | sh"
echo "2. Run: ollama pull qwen3:4b"
echo "3. Get Zep API key from https://www.getzep.com/"
echo "4. Run the app: streamlit run app.py"
echo ""