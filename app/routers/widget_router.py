"""
Rota do chat embutido na Ludos Pro (widget/saldo-chat.js).

Fica DESLIGADA por padrão (WIDGET_HABILITADO=false): ainda não tem limite
de mensagens por pessoa, então não deve ir aberta para produção. Para
testar localmente, ligue no .env.
"""
import logging
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings
from app.rag.chain import responder_widget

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


@router.post("/chat", response_model=WidgetChatResponse, dependencies=[Depends(widget_habilitado)])
def chat_widget(
    payload: WidgetChatRequest,
    responder: Callable[[str], dict] = Depends(get_responder),
) -> WidgetChatResponse:
    try:
        resultado = responder(payload.mensagem.strip())
    except Exception:
        # não devolve detalhes do erro para o navegador
        logger.exception("Falha ao responder pelo widget")
        raise HTTPException(status_code=503, detail="Assistente indisponível")
    return WidgetChatResponse(**resultado)
