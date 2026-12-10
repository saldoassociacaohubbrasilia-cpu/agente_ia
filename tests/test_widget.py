"""
Testes do chat do widget: filtro de dados pessoais, limite de mensagens e
a rota /api/v1/widget/chat. Sem IA nem Qdrant de verdade.
"""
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

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import widget_router  # noqa: E402
from app.seguranca.dados_pessoais import mascarar_dados_pessoais  # noqa: E402
from app.seguranca.limite_mensagens import ConfigLimites, LimitadorDeMensagens, LimiteExcedido  # noqa: E402

SESSAO = "sessao-de-teste-1"


# --- 1. Filtro de dados pessoais ---------------------------------------------


@pytest.mark.parametrize(
    "entrada, esperado",
    [
        ("meu cpf é 529.982.247-25", "meu cpf é [CPF]"),
        ("cpf 52998224725 ok", "cpf [CPF] ok"),
        ("escreve pra maria.silva@escola.df.gov.br", "escreve pra [EMAIL]"),
        ("liga (61) 99999-8888", "liga [TELEFONE]"),
        ("liga +55 61 99999-8888", "liga [TELEFONE]"),
        ("fixo 61 3333-4444", "fixo [TELEFONE]"),
        ("celular 61999998888", "celular [TELEFONE]"),
        ("moro no CEP 70040-010", "moro no CEP [CEP]"),
        ("cartão 4111 1111 1111 1111", "cartão [CARTAO]"),
        ("cnpj 11.222.333/0001-81", "cnpj [CNPJ]"),
        ("meu RG: 1.234.567", "meu [RG]"),
        ("minha senha é Abc@123", "minha senha é [SENHA]"),
        ("senha: xyz", "senha: [SENHA]"),
    ],
)
def test_mascara_dados_pessoais(entrada, esperado):
    assert mascarar_dados_pessoais(entrada) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "Como cadastro uma turma no módulo 2?",
        "esqueci minha senha e não consigo entrar",
        "O curso tem 12h e 600 pontos, começa em 2026",
        "página 45 do manual",
    ],
)
def test_nao_mexe_em_texto_comum(texto):
    assert mascarar_dados_pessoais(texto) == texto


# --- 2. Limitador de mensagens ------------------------------------------------


class Relogio:
    def __init__(self, agora=1_000_000.0):
        self.agora = agora

    def __call__(self):
        return self.agora


def _limitador(relogio, **kw):
    padrao = dict(sessao_por_minuto=3, sessao_por_dia=5, ip_por_minuto=4, ip_por_dia=100, global_por_dia=1000)
    padrao.update(kw)
    return LimitadorDeMensagens(ConfigLimites(**padrao), relogio=relogio)


def test_limite_por_sessao_por_minuto_e_volta_no_minuto_seguinte():
    r = Relogio(1_000_020.0)
    lim = _limitador(r)
    for _ in range(3):
        lim.registrar("s1", "1.1.1.1")
    with pytest.raises(LimiteExcedido) as exc:
        lim.registrar("s1", "1.1.1.1")
    assert exc.value.escopo == "sessao"
    r.agora += 60
    lim.registrar("s1", "1.1.1.1")  # minuto novo: liberado


def test_limite_por_dia_da_sessao():
    r = Relogio()
    lim = _limitador(r, sessao_por_minuto=100, ip_por_minuto=100)
    for _ in range(5):
        lim.registrar("s1", "1.1.1.1")
    with pytest.raises(LimiteExcedido):
        lim.registrar("s1", "1.1.1.1")


def test_ip_compartilhado_limita_varias_sessoes():
    lim = _limitador(Relogio())
    for i in range(4):
        lim.registrar(f"s{i}", "2.2.2.2")
    with pytest.raises(LimiteExcedido) as exc:
        lim.registrar("s-nova", "2.2.2.2")
    assert exc.value.escopo == "ip"
    lim.registrar("s-nova", "3.3.3.3")  # outro IP segue livre


def test_limite_global():
    lim = _limitador(Relogio(), global_por_dia=2)
    lim.registrar("a", "1.1.1.1")
    lim.registrar("b", "2.2.2.2")
    with pytest.raises(LimiteExcedido) as exc:
        lim.registrar("c", "3.3.3.3")
    assert exc.value.escopo == "global"


def test_mensagem_recusada_nao_gasta_cota():
    lim = _limitador(Relogio(), sessao_por_minuto=1, global_por_dia=2)
    lim.registrar("s1", "1.1.1.1")
    with pytest.raises(LimiteExcedido):
        lim.registrar("s1", "1.1.1.1")
    lim.registrar("s2", "2.2.2.2")  # a recusada acima não contou no global


def test_bloqueio_temporario_depois_de_tres_infracoes():
    r = Relogio(1_000_020.0)
    lim = _limitador(r, sessao_por_minuto=1, bloqueio_segundos=900)
    for _ in range(3):
        lim.registrar("s1", "1.1.1.1")
        with pytest.raises(LimiteExcedido):
            lim.registrar("s1", "1.1.1.1")
        r.agora += 60
    with pytest.raises(LimiteExcedido) as exc:
        lim.registrar("s1", "1.1.1.1")  # minuto novo, mas está bloqueada
    assert exc.value.tentar_em_segundos > 60
    r.agora += 900
    lim.registrar("s1", "1.1.1.1")


# --- 3. Rota /api/v1/widget/chat ---------------------------------------------


@pytest.fixture
def cliente(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "WIDGET_HABILITADO", True)
    monkeypatch.setattr(s, "CONFIAR_CLOUDFLARE", False)
    perguntas = []

    def responder_falso(pergunta):
        perguntas.append(pergunta)
        return {"resposta": "ok", "precisa_suporte": False}

    app.dependency_overrides[widget_router.get_responder] = lambda: responder_falso
    limitador = _limitador(Relogio(), sessao_por_minuto=2, ip_por_minuto=100, global_por_dia=1000)
    app.dependency_overrides[widget_router.get_limitador] = lambda: limitador
    with TestClient(app) as c:
        c.perguntas = perguntas
        yield c
    app.dependency_overrides.clear()


def _enviar(c, mensagem="oi", sessao=SESSAO, **kw):
    return c.post("/api/v1/widget/chat", json={"mensagem": mensagem, "session_id": sessao}, **kw)


def test_rota_responde(cliente):
    r = _enviar(cliente)
    assert r.status_code == 200
    assert r.json() == {"resposta": "ok", "precisa_suporte": False}


def test_rota_devolve_429_com_retry_after(cliente):
    _enviar(cliente)
    _enviar(cliente)
    r = _enviar(cliente)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1


def test_rota_desligada_da_404(cliente, monkeypatch):
    monkeypatch.setattr(get_settings(), "WIDGET_HABILITADO", False)
    assert _enviar(cliente).status_code == 404


def test_cabecalho_cloudflare_ignorado_sem_configuracao(cliente):
    # com CONFIAR_CLOUDFLARE=false, trocar o cabeçalho não escapa do limite
    _enviar(cliente, headers={"CF-Connecting-IP": "9.9.9.1"})
    _enviar(cliente, headers={"CF-Connecting-IP": "9.9.9.2"})
    assert _enviar(cliente, headers={"CF-Connecting-IP": "9.9.9.3"}).status_code == 429


def test_validacao_da_entrada(cliente):
    assert _enviar(cliente, mensagem="x" * 1001).status_code == 422
    assert _enviar(cliente, sessao="<script>").status_code == 422
