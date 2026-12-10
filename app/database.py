"""
Engine do SQLAlchemy + sessão por request.

Localmente usa SQLite (um arquivo só, zero configuração). Em produção
(Dokploy) usa PostgreSQL: basta o DATABASE_URL apontar para ele, por
exemplo postgresql://usuario:senha@postgres:5432/assistente. As tabelas
são criadas na primeira subida da API (app/main.py).
"""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()


def _normalizar_url(url: str) -> str:
    # Alguns painéis entregam "postgres://", que o SQLAlchemy 2 não aceita.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    # O SQLAlchemy 2.1 usa o driver psycopg (3) por padrão; o projeto usa o
    # psycopg2 (psycopg2-binary no requirements). Deixa o driver explícito.
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://") :]
    return url


DATABASE_URL = _normalizar_url(settings.DATABASE_URL)

if DATABASE_URL.startswith("sqlite"):
    # check_same_thread só é necessário pro SQLite (o FastAPI atende
    # requests em threads diferentes).
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    # pool_pre_ping: testa a conexão antes de usar, para a API não quebrar
    # depois que o PostgreSQL reinicia (num deploy ou atualização).
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=1800)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
