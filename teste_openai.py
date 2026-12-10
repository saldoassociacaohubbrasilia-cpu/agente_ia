"""Teste rápido: confirma se a chave da OpenAI (lida do .env) funciona.

Uso: python teste_openai.py
Gasta uma fração de centavo.
"""
from app.rag.llm import novo_modelo_chat
from app.rag.vectorstore import get_embeddings

resposta = novo_modelo_chat().invoke("Responda só com: a chave da OpenAI está funcionando.")
print("Chat:", resposta.content)
print("Embeddings: vetor com", len(get_embeddings().embed_query("teste")), "dimensões (esperado: 1536)")
