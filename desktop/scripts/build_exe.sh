#!/bin/sh
# Build a self-contained folder with PyInstaller: dist/live-captions/
# Run from desktop/ inside an environment that has `pip install -e '.[build]'`.
set -e
pyinstaller --noconfirm --clean --windowed --name live-captions --paths . \
  --icon ../Resources/AppIcon.png \
  --collect-data soundcard \
  --collect-data faster_whisper \
  --collect-all ctranslate2 \
  --exclude-module onnxruntime \
  --exclude-module torch \
  scripts/entry.py
