#!/bin/bash
# Finder에서 더블클릭하면 이 스크립트가 Terminal에서 실행되어 CLI + OpenCV preview 앱을 띄운다.
cd "$(dirname "$0")"

if [ ! -x "venv/bin/python" ]; then
    echo "[ERROR] venv/bin/python not found."
    echo "Please create the virtual environment first: python3 -m venv venv"
    echo "Then install dependencies: venv/bin/pip install -r requirements.txt"
    read -p "Press Enter to close this window..."
    exit 1
fi

./venv/bin/python main.py
read -p "Press Enter to close this window..."
