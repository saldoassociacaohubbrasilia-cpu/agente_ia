# Imagem da API do Assistente Saldo+ (usada pelo Dokploy).
# Teste local: docker compose up -d --build
FROM python:3.12.7-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependências primeiro: assim o Docker reaproveita essa camada quando só o código muda.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY scripts ./scripts

# Pré-compila o código: o usuário sem privilégios (abaixo) não pode gravar o
# cache do Python, e sem isso cada início da API refaria esse trabalho.
RUN python -m compileall -q /app /usr/local/lib/python3.12/site-packages

# Roda sem ser root: se alguém explorar uma falha na API, não ganha controle do container.
RUN useradd --create-home --uid 10001 assistente
USER assistente

EXPOSE 8000

# start-period longo: carregar as bibliotecas da OpenAI e do Qdrant leva uns 15 s.
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"

# 1 worker de propósito: o limite de mensagens fica na memória do processo.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
