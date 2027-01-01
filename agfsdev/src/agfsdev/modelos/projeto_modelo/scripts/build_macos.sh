#!/usr/bin/env bash
# Gera o aplicativo do {{NOME}} no macOS e cria uma imagem .dmg.
set -euo pipefail
python3 -m pip install -r requirements.txt pyinstaller
python3 -m agfsdev.build --entrada main.py --nome {{PACOTE}} --versao 1.0.0 --uma-pasta
if [ -d "dist/{{PACOTE}}.app" ]; then
  hdiutil create -volname "{{NOME}}" -srcfolder "dist/{{PACOTE}}.app" -ov -format UDZO "dist/{{PACOTE}}.dmg"
  echo "Imagem criada: dist/{{PACOTE}}.dmg"
fi
