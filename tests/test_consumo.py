"""Testes do registro de consumo da OpenAI e da rota de administração."""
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

from unittest.mock import patch  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402

import app.rag.chain as chain  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import ConsumoIA  # noqa: E402
from app.rag.consumo import registrar_consumo  # noqa: E402

CHAVE_ADMIN = "a" * 40


def _resposta(entrada, saida, texto="ok"):
    return AIMessage(
        content=texto,
        usage_metadata={"input_tokens": entrada, "output_tokens": saida, "total_tokens": entrada + saida},
    )


@pytest.fixture(autouse=True)
def banco_limpo():
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        db.query(ConsumoIA).delete()
        db.commit()
    yield


def _linhas():
    with SessionLocal() as db:
        return db.query(ConsumoIA).all()


def test_registra_soma_de_tokens_e_custo():
    registrar_consumo("professor", [_resposta(1000, 100), _resposta(500, 50)])
    (linha,) = _linhas()
    assert (linha.origem, linha.chamadas, linha.tokens_entrada, linha.tokens_saida) == ("professor", 2, 1500, 150)
    # 1500 * 0,10/1M + 150 * 0,50/1M
    assert linha.custo_usd == pytest.approx(0.000225)


def test_registro_que_falha_nao_derruba_a_resposta():
    with patch("app.rag.consumo.SessionLocal", side_effect=RuntimeError("banco fora do ar")):
        registrar_consumo("widget", [_resposta(10, 10)])  # não levanta erro


def test_nao_guarda_texto_da_conversa():
    colunas = set(ConsumoIA.__table__.columns.keys())
    esperado = {"id", "created_at", "origem", "modelo", "chamadas", "tokens_entrada", "tokens_saida", "custo_usd"}
    assert colunas == esperado


def test_widget_registra_consumo():
    class Doc:
        page_content = "trecho"
        metadata = {"source": "manual.pdf", "page": 3}

    class Vetores:
        def similarity_search(self, q, k):
            return [Doc()]

    class Modelo:
        def invoke(self, mensagens):
            return _resposta(2500, 300, "Resposta (Fonte: manual.pdf, p. 3)")

    with patch.object(chain, "get_vectorstore", return_value=Vetores()), patch.object(
        chain, "novo_modelo_chat", return_value=Modelo()
    ):
        chain.responder_widget("como cadastro uma turma?")
    (linha,) = _linhas()
    assert (linha.origem, linha.tokens_entrada, linha.tokens_saida) == ("widget", 2500, 300)


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_API_KEY", CHAVE_ADMIN)
    with TestClient(app) as c:
        yield c


def test_rota_admin_sem_chave_configurada_nao_existe(cliente, monkeypatch):
    monkeypatch.setattr(get_settings(), "ADMIN_API_KEY", None)
    assert cliente.get("/api/v1/admin/consumo", headers={"X-Admin-Key": CHAVE_ADMIN}).status_code == 404


def test_rota_admin_recusa_chave_errada(cliente):
    assert cliente.get("/api/v1/admin/consumo").status_code == 401
    assert cliente.get("/api/v1/admin/consumo", headers={"X-Admin-Key": "b" * 40}).status_code == 401


def test_rota_admin_resume_por_dia(cliente):
    registrar_consumo("widget", [_resposta(2000, 200)])
    registrar_consumo("widget", [_resposta(2000, 200)])
    registrar_consumo("professor", [_resposta(1000, 100)])
    r = cliente.get("/api/v1/admin/consumo?dias=7", headers={"X-Admin-Key": CHAVE_ADMIN})
    assert r.status_code == 200
    corpo = r.json()
    assert corpo["total"]["respostas"] == 3
    assert corpo["total"]["tokens_entrada"] == 5000
    assert corpo["dias"][0]["por_origem"] == {"widget": 2, "professor": 1}
    assert corpo["total"]["custo_usd"] == pytest.approx(0.00075, abs=1e-6)
