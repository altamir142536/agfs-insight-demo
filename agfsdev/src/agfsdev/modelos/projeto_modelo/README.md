# {{NOME}}

{{DESCRICAO}}. Projeto criado com o AGFSDev ({{EMPRESA}}, {{ANO}}).

## Rodar
    pip install -r requirements.txt
    python main.py

## Testar
    pip install pytest pytest-qt
    pytest

## Gerar o executável (no sistema em que ele vai rodar)
    Windows:  scripts\build_windows.bat
    Linux:    ./scripts/build_linux.sh
    macOS:    ./scripts/build_macos.sh
O resultado fica em `dist/` (um .zip com o executável e o arquivo `.sha256` de conferência).
