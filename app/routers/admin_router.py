"""
Rotas de administração. Hoje: resumo do consumo da OpenAI.

Só existem se ADMIN_API_KEY estiver configurada (sem ela, respondem 404).
A chave vai no cabeçalho X-Admin-Key. Exemplo:
    curl -H "X-Admin-Key: SUA_CHAVE" https://api.../api/v1/admin/consumo?dias=7
"""
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.rag.consumo import resumo_consumo

router = APIRouter(prefix="/admin", tags=["admin"], include_in_schema=False)


def exigir_admin(x_admin_key: str | None = Header(default=None)) -> None:
    chave = get_settings().ADMIN_API_KEY
    if not chave:
        raise HTTPException(status_code=404, detail="Not Found")
    if not x_admin_key or not secrets.compare_digest(x_admin_key, chave):
        raise HTTPException(status_code=401, detail="Não autorizado")


@router.get("/consumo", dependencies=[Depends(exigir_admin)])
def consumo(dias: int = Query(7, ge=1, le=90), db: Session = Depends(get_db)) -> dict:
    return resumo_consumo(db, dias)
