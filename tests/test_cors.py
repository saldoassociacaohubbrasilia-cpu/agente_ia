"""Testes do CORS: só os sites configurados podem chamar a API pelo navegador."""
import os

os.environ.setdefault("SECRET_KEY", "chave-de-teste-com-pelo-menos-32-caracteres")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_teachers.db")
os.environ.setdefault("QDRANT_URL", "http://localhost:6333")
os.environ.setdefault("QDRANT_API_KEY", "chave-de-teste")
os.environ.setdefault("OPENAI_API_KEY", "chave-de-teste")
os.environ.setdefault("SMTP_HOST", "smtp.invalido.teste")
os.environ.setdefault("SMTP_USER", "teste@teste.com")
os.environ.setdefault("SMTP_PASSWORD", "chave-de-teste")
os.environ.setdefault("SMTP_FROM", "teste@teste.com")
os.environ.setdefault("SUPPORT_EMAIL_TO", "suporte@teste.com")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import app  # noqa: E402

PERMITIDA = "http://localhost:5500"  # está no padrão e no .env.example
cliente = TestClient(app)


def _preflight(origem, metodo="POST", cabecalhos="content-type"):
    return cliente.options(
        "/api/v1/widget/chat",
        headers={
            "Origin": origem,
            "Access-Control-Request-Method": metodo,
            "Access-Control-Request-Headers": cabecalhos,
        },
    )


def test_origem_permitida_passa():
    r = _preflight(PERMITIDA)
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == PERMITIDA
    assert "access-control-allow-credentials" not in r.headers  # sem cookies


def test_site_desconhecido_e_barrado():
    r = _preflight("https://site-malicioso.example")
    assert r.status_code == 400
    assert "access-control-allow-origin" not in r.headers


def test_metodo_nao_usado_e_barrado():
    assert _preflight(PERMITIDA, metodo="DELETE").status_code == 400


def test_cabecalho_nao_usado_e_barrado():
    assert _preflight(PERMITIDA, cabecalhos="x-admin-key").status_code == 400


@pytest.mark.parametrize(
    "origens",
    ["*", "http://site.com", "https://saldo.ludos.pro/", "https://saldo.ludos.pro/#/courses", "ftp://x.com"],
)
def test_configuracao_insegura_e_recusada(origens):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, CORS_ORIGINS=origens)


def test_configuracao_valida_e_aceita():
    s = Settings(_env_file=None, CORS_ORIGINS="https://saldo.ludos.pro, http://localhost:5500,http://127.0.0.1:8080")
    assert s.cors_origins_list == ["https://saldo.ludos.pro", "http://localhost:5500", "http://127.0.0.1:8080"]
