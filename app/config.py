"""
Configurações centrais da aplicação.

Tudo que muda entre "rodando no seu PC" e "rodando em produção" mora aqui,
lido a partir de variáveis de ambiente (.env). Nunca hardcode uma chave de
API no código — é assim que ela vaza pro GitHub sem querer.
"""
import re
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("*", mode="before")
    @classmethod
    def _strip_strings(cls, v):
        # Campos colados manualmente no painel do Render (ou outro provedor)
        # às vezes carregam uma quebra de linha ou espaço invisível no final
        # — o suficiente pra virar "postgres\n" em vez de "postgres" e
        # quebrar a conexão. Tira isso de toda variável de ambiente lida.
        return v.strip() if isinstance(v, str) else v

    @field_validator("CORS_ORIGINS")
    @classmethod
    def _validar_cors(cls, v: str) -> str:
        for origem in (o.strip() for o in v.split(",") if o.strip()):
            if origem == "*":
                raise ValueError('CORS_ORIGINS não pode ser "*" (liberaria qualquer site)')
            local = re.fullmatch(r"http://(localhost|127\.0\.0\.1)(:\d+)?", origem)
            seguro = re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d+)?", origem)
            if not (local or seguro):
                raise ValueError(
                    f"Origem inválida em CORS_ORIGINS: {origem!r}. Use https://dominio "
                    "(sem barra no fim nem caminho) ou http://localhost:PORTA"
                )
        return v

    @field_validator("ADMIN_API_KEY", mode="before")
    @classmethod
    def _admin_vazia_desliga(cls, v):
        # "ADMIN_API_KEY=" vazio no .env significa "rota desligada", não erro
        return v or None

    # --- Autenticação ---
    # gere com: python -c "import secrets; print(secrets.token_hex(32))"
    SECRET_KEY: str = Field(..., min_length=32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480  # 8h — dura um dia de trabalho do professor

    # --- Banco de dados de login (professores) ---
    # Não tem nada a ver com o banco vetorial — esse aqui só guarda usuário/senha.
    DATABASE_URL: str = "sqlite:///./teachers.db"

    # --- Banco vetorial (Qdrant rodando numa EC2 free tier na AWS) ---
    QDRANT_URL: str  # ex: http://SEU_IP_PUBLICO_EC2:6333
    QDRANT_API_KEY: str
    # Coleção com embeddings da OpenAI (1536 dimensões). A coleção antiga,
    # "materiais_pedagogicos", tem embeddings do Gemini e NÃO é compatível.
    QDRANT_COLLECTION_NAME: str = "materiais_saldo_openai"

    # --- OpenAI API (chat + embeddings — provedor único) ---
    # Use a API (platform.openai.com, pago por uso), não o ChatGPT.
    # Crie a chave num projeto exclusivo do assistente, com limite de gasto.
    OPENAI_API_KEY: str
    OPENAI_CHAT_MODEL: str = "gpt-6-luna"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    OPENAI_TIMEOUT_SEGUNDOS: float = 30
    # Preço por milhão de tokens, só para estimar o gasto (app/rag/consumo.py).
    # Confira em openai.com/api/pricing quando trocar de modelo.
    OPENAI_PRECO_ENTRADA_USD_POR_MILHAO: float = 0.10
    OPENAI_PRECO_SAIDA_USD_POR_MILHAO: float = 0.50

    # --- Administração ---
    # Chave para GET /api/v1/admin/consumo (cabeçalho X-Admin-Key). Sem ela,
    # a rota não existe. Gere com: python -c "import secrets; print(secrets.token_hex(32))"
    ADMIN_API_KEY: str | None = Field(default=None, min_length=32)

    # --- CORS: quais sites podem chamar a API pelo navegador ---
    # Separe por vírgula. Em produção: só https (ex: https://saldo.ludos.pro).
    # http só é aceito para localhost/127.0.0.1 (testes no seu computador).
    # "*" (qualquer site) é recusado de propósito.
    CORS_ORIGINS: str = "http://localhost:5500"

    # --- Frontend: usado só pra montar o link de redefinição de senha no e-mail ---
    FRONTEND_URL: str = "http://localhost:5173"
    RESET_TOKEN_EXPIRE_MINUTES: int = 30

    # --- E-mail (abertura de chamado) ---
    # Qualquer provedor SMTP serve — Gmail com "senha de app", Outlook, etc.
    SMTP_HOST: str
    SMTP_PORT: int = 587
    SMTP_USER: str
    SMTP_PASSWORD: str
    SMTP_FROM: str
    SUPPORT_EMAIL_TO: str  # pra onde vai o e-mail de chamado aberto (ex: suporte@seuprograma.org)

    # --- Relatório da turma ---
    # Opcional: URL base do backend do Saldo+, se quiser que o relatório
    # busque dados ao vivo da API em vez de depender só de planilha
    # carregada manualmente. Ex: https://saldo-backend.onrender.com
    SALDO_API_BASE_URL: str | None = None

    # --- Chat embutido na Ludos (widget) ---
    # Desligado por padrão: ainda não tem limite de mensagens por pessoa.
    # Ligue só para teste local (WIDGET_HABILITADO=true no .env).
    WIDGET_HABILITADO: bool = False

    # Limite de mensagens do widget. O por IP é folgado de propósito: uma
    # escola inteira costuma sair para a internet pelo mesmo IP.
    WIDGET_LIMITE_SESSAO_MINUTO: int = 6
    WIDGET_LIMITE_SESSAO_DIA: int = 60
    WIDGET_LIMITE_IP_MINUTO: int = 60
    WIDGET_LIMITE_IP_DIA: int = 1_500
    WIDGET_LIMITE_GLOBAL_DIA: int = 5_000  # disjuntor: acima disso, o widget manda para o suporte
    WIDGET_BLOQUEIO_MINUTOS: int = 15  # após estourar o limite por minuto 3 vezes em 10 minutos

    # true SÓ quando a API estiver atrás do Cloudflare E o servidor aceitar
    # conexões apenas dos IPs do Cloudflare. Sem isso, qualquer pessoa forja
    # o cabeçalho CF-Connecting-IP e escapa do limite por IP.
    CONFIAR_CLOUDFLARE: bool = False

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
