# AGFS Insight: DEMONSTRAÇÃO para publicar no Render (dados simulados).
# Estrutura esperada na raiz do repositório: agfsdev/  agfs_insight/  Dockerfile  render.yaml
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# A AGFSDev não está no PyPI: instala a partir da pasta, junto com as dependências da API.
COPY agfsdev ./agfsdev
COPY agfs_insight ./agfs_insight
RUN pip install "./agfsdev[api]" && pip install ./agfs_insight --no-deps \
    && useradd --create-home app
USER app

# O Render informa a porta na variável PORT. A senha pública vem de INSIGHT_SENHA_DEMO (defina no painel do Render).
CMD ["sh", "-c", "insight demo --host 0.0.0.0 --porta ${PORT:-10000} --https"]
