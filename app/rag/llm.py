"""
Um só lugar para criar o modelo de chat da OpenAI.

chain.py e relatorios.py usam esta função; assim, trocar de modelo ou de
provedor é mudar só aqui (e em vectorstore.py, para os embeddings).
"""
from langchain_openai import ChatOpenAI

from app.config import get_settings


def novo_modelo_chat() -> ChatOpenAI:
    settings = get_settings()
    # temperature=1 de propósito: é o padrão da OpenAI. Esta versão do
    # langchain-openai sempre envia o campo (0.7 se não for informado), e
    # alguns modelos novos recusam qualquer valor diferente do padrão.
    return ChatOpenAI(
        model=settings.OPENAI_CHAT_MODEL,
        api_key=settings.OPENAI_API_KEY,
        temperature=1,
        timeout=settings.OPENAI_TIMEOUT_SEGUNDOS,
        max_retries=2,
    )
