"""
Registro e resumo do consumo da OpenAI (tokens e custo estimado).

O registro nunca derruba a resposta: se falhar, só vai para o log.
O gasto oficial continua sendo o do painel da OpenAI; aqui é uma estimativa
para acompanhar o dia a dia e perceber abuso cedo.

Não conta os embeddings das perguntas: custam cerca de US$ 0,02 por milhão
de tokens, menos de 1% do total.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import ConsumoIA

logger = logging.getLogger(__name__)


def _uso(resposta) -> tuple[int, int]:
    uso = getattr(resposta, "usage_metadata", None) or {}
    return int(uso.get("input_tokens", 0) or 0), int(uso.get("output_tokens", 0) or 0)


def custo_estimado_usd(tokens_entrada: int, tokens_saida: int) -> float:
    s = get_settings()
    return (
        tokens_entrada / 1_000_000 * s.OPENAI_PRECO_ENTRADA_USD_POR_MILHAO
        + tokens_saida / 1_000_000 * s.OPENAI_PRECO_SAIDA_USD_POR_MILHAO
    )


def registrar_consumo(origem: str, respostas: Iterable) -> None:
    """Grava uma linha com a soma dos tokens das chamadas feitas para uma resposta."""
    try:
        respostas = list(respostas)
        if not respostas:
            return
        entrada = saida = 0
        for r in respostas:
            e, s = _uso(r)
            entrada += e
            saida += s
        with SessionLocal() as db:
            db.add(
                ConsumoIA(
                    origem=origem,
                    modelo=get_settings().OPENAI_CHAT_MODEL,
                    chamadas=len(respostas),
                    tokens_entrada=entrada,
                    tokens_saida=saida,
                    custo_usd=custo_estimado_usd(entrada, saida),
                )
            )
            db.commit()
    except Exception:
        logger.exception("Falha ao registrar o consumo da IA")


def resumo_consumo(db: Session, dias: int) -> dict:
    """Totais por dia (UTC) e por origem dos últimos `dias` dias, mais recente primeiro."""
    hoje_utc = datetime.now(timezone.utc).date()
    desde = datetime.combine(hoje_utc - timedelta(days=dias - 1), datetime.min.time())
    dia = func.date(ConsumoIA.created_at)
    linhas = (
        db.query(
            dia.label("dia"),
            ConsumoIA.origem,
            func.count(ConsumoIA.id),
            func.sum(ConsumoIA.tokens_entrada),
            func.sum(ConsumoIA.tokens_saida),
            func.sum(ConsumoIA.custo_usd),
        )
        .filter(ConsumoIA.created_at >= desde)
        .group_by(dia, ConsumoIA.origem)
        .all()
    )

    por_dia: dict[str, dict] = {}
    for dia_valor, origem, respostas, entrada, saida, custo in linhas:
        chave = str(dia_valor)
        vazio = {"dia": chave, "respostas": 0, "tokens_entrada": 0, "tokens_saida": 0, "custo_usd": 0.0}
        d = por_dia.setdefault(chave, {**vazio, "por_origem": {}})
        d["respostas"] += respostas
        d["tokens_entrada"] += int(entrada or 0)
        d["tokens_saida"] += int(saida or 0)
        d["custo_usd"] += float(custo or 0)
        d["por_origem"][origem] = respostas

    dias_lista = sorted(por_dia.values(), key=lambda d: d["dia"], reverse=True)
    for d in dias_lista:
        d["custo_usd"] = round(d["custo_usd"], 6)
    total = {
        "respostas": sum(d["respostas"] for d in dias_lista),
        "tokens_entrada": sum(d["tokens_entrada"] for d in dias_lista),
        "tokens_saida": sum(d["tokens_saida"] for d in dias_lista),
        "custo_usd": round(sum(d["custo_usd"] for d in dias_lista), 6),
    }
    return {"periodo_dias": dias, "fuso": "UTC", "total": total, "dias": dias_lista}
