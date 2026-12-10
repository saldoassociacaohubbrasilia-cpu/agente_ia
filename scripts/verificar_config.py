"""
Confere a configuração do projeto (roda na verificação automática do GitHub).

1. Toda variável que a API lê (app/config.py) está documentada no .env.example.
2. O .env.example não tem cara de conter chave de verdade.

Uso: python scripts/verificar_config.py
"""
import re
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.config import Settings  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
PARECE_SEGREDO = [
    (re.compile(r"sk-[A-Za-z0-9_-]{20,}"), "chave da OpenAI"),
    (re.compile(r"\b[0-9a-f]{40,}\b"), "chave hexadecimal longa"),
    (re.compile(r"AKIA[0-9A-Z]{16}"), "chave da AWS"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "chave privada"),
]


def main() -> int:
    exemplo = (RAIZ / ".env.example").read_text(encoding="utf-8")
    documentadas = set(re.findall(r"^\s*#?\s*([A-Z][A-Z0-9_]*)=", exemplo, flags=re.MULTILINE))
    problemas = []

    for nome, campo in Settings.model_fields.items():
        if nome not in documentadas:
            tipo = "obrigatória" if campo.is_required() else "opcional"
            problemas.append(f"{nome} ({tipo}) não está no .env.example")

    for padrao, descricao in PARECE_SEGREDO:
        if padrao.search(exemplo):
            problemas.append(f".env.example parece conter {descricao}: use um valor de exemplo")

    if problemas:
        print("Problemas na configuração:")
        for p in problemas:
            print(f"  - {p}")
        return 1
    print(f"Configuração ok: {len(Settings.model_fields)} variáveis documentadas no .env.example.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
