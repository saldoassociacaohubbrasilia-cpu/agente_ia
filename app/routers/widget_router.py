"""
Rota do chat embutido na Ludos Pro (widget/saldo-chat.js).

Fica DESLIGADA por padrão (WIDGET_HABILITADO=false). Para testar
localmente, ligue no .env.

Proteções desta rota:
- limite de mensagens por sessão, por IP e global (app/seguranca/limite_mensagens.py);
- dados pessoais mascarados antes de ir para a IA (feito em app/rag/chain.py);
- mensagem de até 1000 caracteres;
- erros internos nunca são devolvidos ao navegador.
"""
import logging
from functools import lru_cache
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.config import get_settings
from app.rag.chain import responder_widget
from app.seguranca.limite_mensagens import ConfigLimites, LimitadorDeMensagens, LimiteExcedido

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/widget", tags=["widget"])


class WidgetChatRequest(BaseModel):
    mensagem: str = Field(..., min_length=1, max_length=1000)
    session_id: str = Field(..., min_length=8, max_length=64, pattern=r"^[A-Za-z0-9-]+$")


class WidgetChatResponse(BaseModel):
    resposta: str
    precisa_suporte: bool


def widget_habilitado() -> None:
    if not get_settings().WIDGET_HABILITADO:
        raise HTTPException(status_code=404, detail="Not Found")


def get_responder() -> Callable[[str], dict]:
    """Indireção para os testes trocarem por um dublê (sem IA nem Qdrant)."""
    return responder_widget


@lru_cache
def get_limitador() -> LimitadorDeMensagens:
    s = get_settings()
    return LimitadorDeMensagens(
        ConfigLimites(
            sessao_por_minuto=s.WIDGET_LIMITE_SESSAO_MINUTO,
            sessao_por_dia=s.WIDGET_LIMITE_SESSAO_DIA,
            ip_por_minuto=s.WIDGET_LIMITE_IP_MINUTO,
            ip_por_dia=s.WIDGET_LIMITE_IP_DIA,
            global_por_dia=s.WIDGET_LIMITE_GLOBAL_DIA,
            bloqueio_segundos=s.WIDGET_BLOQUEIO_MINUTOS * 60,
        )
    )


def ip_do_cliente(request: Request) -> str:
    if get_settings().CONFIAR_CLOUDFLARE:
        ip_cloudflare = request.headers.get("cf-connecting-ip", "").strip()
        if ip_cloudflare:
            return ip_cloudflare[:64]
    return request.client.host if request.client else "desconhecido"


@router.post("/chat", response_model=WidgetChatResponse, dependencies=[Depends(widget_habilitado)])
def chat_widget(
    payload: WidgetChatRequest,
    request: Request,
    responder: Callable[[str], dict] = Depends(get_responder),
    limitador: LimitadorDeMensagens = Depends(get_limitador),
) -> WidgetChatResponse:
    try:
        limitador.registrar(payload.session_id, ip_do_cliente(request))
    except LimiteExcedido as exc:
        if exc.escopo == "global":
            # cota do dia do assistente inteiro acabou: o widget mostra o botão do suporte
            logger.warning("Limite global diário do widget atingido")
            raise HTTPException(status_code=503, detail="Assistente indisponível") from None
        raise HTTPException(
            status_code=429,
            detail="Muitas mensagens seguidas",
            headers={"Retry-After": str(exc.tentar_em_segundos)},
        ) from None

    try:
        resultado = responder(payload.mensagem.strip())
    except Exception:
        # não devolve detalhes do erro para o navegador
        logger.exception("Falha ao responder pelo widget")
        raise HTTPException(status_code=503, detail="Assistente indisponível") from None
    return WidgetChatResponse(**resultado)
