from __future__ import annotations

from datetime import date, datetime
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from app.services.article_finder import encontrar_artigo_estudo_recente
from app.services.sentinela_parser import fetch_article, parse_article
from app.services.gemini_client import gerar_respostas

app = FastAPI(
    title="Sentinela IA",
    description="API para localizar e interpretar automaticamente o artigo semanal da Sentinela no JW.org, com fallback para WOL.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def validar_url_jw(url: str) -> None:
    try:
        parsed = urlparse(url)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="URL inválida.") from exc

    if parsed.scheme not in ("http", "https"):
        raise HTTPException(status_code=400, detail="A URL precisa usar http ou https.")

    hostname = (parsed.hostname or "").lower()
    if hostname not in {"www.jw.org", "jw.org", "wol.jw.org"}:
        raise HTTPException(
            status_code=400,
            detail="A URL precisa pertencer ao jw.org ou wol.jw.org.",
        )


def processar_artigo(url_artigo: str, data_consulta: date, com_respostas: bool = False) -> dict:
    validar_url_jw(url_artigo)

    try:
        html = fetch_article(url_artigo)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail={"erro": "Não foi possível acessar o artigo.", "detalhes": str(exc), "url": url_artigo},
        ) from exc

    try:
        artigo = parse_article(html, url_artigo)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={"erro": "O artigo foi baixado, mas não foi possível interpretá-lo.", "detalhes": str(exc), "url": url_artigo},
        ) from exc

    items = artigo.get("items", [])
    if not items:
        raise HTTPException(
            status_code=422,
            detail={"erro": "O artigo foi encontrado, mas nenhuma pergunta ou parágrafo foi identificado.", "url": url_artigo},
        )

    resultado = {
        "status": "ok",
        "data_consulta": data_consulta.isoformat(),
        "fonte": artigo.get("fonte", "jw.org"),
        "url": url_artigo,
        "titulo": artigo.get("titulo", ""),
        "semana": artigo.get("semana", ""),
        "referencia": artigo.get("referencia", ""),
        "objetivo": artigo.get("objetivo", ""),
        "items": items,
        "imagens": artigo.get("imagens", []),
    }

    if com_respostas:
        try:
            resultado["respostas"] = gerar_respostas(resultado)
        except Exception as exc:
            resultado["respostas"] = []
            resultado["gemini_erro"] = str(exc)

    return resultado


@app.get("/")
def raiz():
    return {
        "status": "ok",
        "servico": "Sentinela IA",
        "versao": app.version,
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat() + "Z"}


@app.get("/artigo")
def obter_artigo(
    url: str | None = Query(default=None, description="URL opcional do artigo no JW.org ou WOL."),
    data: date | None = Query(default=None, description="Data da semana a localizar. Formato YYYY-MM-DD."),
    com_respostas: bool = Query(default=False, description="Gera respostas para as perguntas usando Gemini."),
):
    data_busca = data or date.today()

    if url:
        url_artigo = url
        fonte = "manual"
        metadados = {}
    else:
        try:
            metadados = encontrar_artigo_estudo_recente(data_busca)
            url_artigo = metadados["url"]
            fonte = metadados.get("fonte", "jw.org")
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail={
                    "erro": "Não foi possível localizar automaticamente o estudo da semana.",
                    "detalhes": str(exc),
                    "data": data_busca.isoformat(),
                },
            ) from exc

    resultado = processar_artigo(url_artigo, data_busca, com_respostas)
    resultado["fonte_busca"] = fonte
    resultado["localizador"] = metadados
    return resultado


@app.get("/semana")
def semana(
    data: date | None = Query(default=None, description="Data que pertence à semana do estudo."),
    com_respostas: bool = Query(default=True, description="Gera respostas com Gemini."),
):
    data_busca = data or date.today()
    try:
        metadados = encontrar_artigo_estudo_recente(data_busca)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail={
                "erro": "Não foi possível localizar o estudo da semana.",
                "detalhes": str(exc),
                "data": data_busca.isoformat(),
            },
        ) from exc

    resultado = processar_artigo(metadados["url"], data_busca, com_respostas)
    resultado["fonte_busca"] = metadados.get("fonte")
    resultado["localizador"] = metadados
    return resultado
