#!/usr/bin/env bash
# Gera o executável do {{NOME}} no Linux. Rode dentro da pasta do projeto.
set -euo pipefail
python3 -m pip install -r requirements.txt pyinstaller
python3 -m agfsdev.build --entrada main.py --nome {{PACOTE}} --versao 1.0.0
