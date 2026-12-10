"""
Script de ingestão: lê todos os PDFs de uma pasta, quebra em pedaços, gera
embeddings e sobe pro Qdrant na AWS.

Roda LOCAL, na sua máquina — não faz parte da API que fica no ar. Execute
sempre que adicionar ou atualizar um manual pedagógico.

Uso:
    cd caminho/do/projeto
    python scripts/ingest.py --pasta ./documentos --recriar

--recriar apaga a coleção e indexa tudo de novo. Use sempre que mudar,
adicionar ou remover um manual: rodar sem ele numa coleção que já tem
trechos duplicaria tudo, por isso o script se recusa.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from langchain_core.documents import Document  # noqa: E402
from langchain_text_splitters import RecursiveCharacterTextSplitter  # noqa: E402
from pypdf import PdfReader  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.rag.vectorstore import ensure_collection, get_embeddings, get_qdrant_client, get_vectorstore  # noqa: E402

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150

# A API de embeddings da OpenAI tem limite de tokens por minuto, que é
# baixo em contas novas. Lotes de 100 trechos com uma pausa curta ficam
# folgados dentro dele.
LOTE_TAMANHO = 100
PAUSA_ENTRE_LOTES_SEGUNDOS = 2


def carregar_pdfs(pasta: Path) -> list:
    documentos = []
    pdfs = sorted(pasta.glob("*.pdf"))
    if not pdfs:
        print(f"Nenhum PDF encontrado em {pasta}.")
        return documentos

    for pdf_path in pdfs:
        print(f"Lendo {pdf_path.name}...")
        leitor = PdfReader(str(pdf_path))
        for numero, pagina in enumerate(leitor.pages, start=1):
            texto = pagina.extract_text() or ""
            if not texto.strip():
                continue  # página só com imagem: não tem texto para indexar
            documentos.append(
                Document(
                    page_content=texto,
                    # nome curto (não o caminho inteiro) e página contada a partir
                    # de 1, igual ao leitor de PDF, para a citação bater
                    metadata={"source": pdf_path.name, "page": numero},
                )
            )
    return documentos


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingestão de PDFs no banco vetorial.")
    parser.add_argument("--pasta", default="./documentos", help="pasta com os PDFs a ingerir")
    parser.add_argument("--recriar", action="store_true", help="apaga a coleção e indexa tudo de novo")
    args = parser.parse_args()

    pasta = Path(args.pasta)
    if not pasta.exists():
        print(f"Pasta '{pasta}' não existe.")
        return

    documentos = carregar_pdfs(pasta)
    if not documentos:
        return

    splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
    pedacos = splitter.split_documents(documentos)
    print(f"{len(documentos)} páginas -> {len(pedacos)} pedaços de texto.")

    nome_colecao = get_settings().QDRANT_COLLECTION_NAME
    client = get_qdrant_client()
    if client.collection_exists(nome_colecao):
        if args.recriar:
            print(f"Apagando a coleção '{nome_colecao}' para indexar do zero...")
            client.delete_collection(nome_colecao)
        elif client.count(nome_colecao).count > 0:
            print(
                f"A coleção '{nome_colecao}' já tem trechos. Rodar de novo duplicaria tudo.\n"
                "Use --recriar para apagar e indexar do zero."
            )
            return

    embeddings = get_embeddings()
    vector_size = len(embeddings.embed_query("teste de dimensão do vetor"))
    ensure_collection(vector_size)

    vectorstore = get_vectorstore()
    total_lotes = (len(pedacos) + LOTE_TAMANHO - 1) // LOTE_TAMANHO
    for i in range(0, len(pedacos), LOTE_TAMANHO):
        lote = pedacos[i : i + LOTE_TAMANHO]
        numero_lote = i // LOTE_TAMANHO + 1
        print(f"Indexando lote {numero_lote}/{total_lotes} ({len(lote)} pedaços)...")
        vectorstore.add_documents(lote)
        if numero_lote < total_lotes:
            time.sleep(PAUSA_ENTRE_LOTES_SEGUNDOS)
    print(f"Pronto! {len(pedacos)} pedaços indexados na coleção '{vectorstore.collection_name}' do Qdrant.")


if __name__ == "__main__":
    main()
