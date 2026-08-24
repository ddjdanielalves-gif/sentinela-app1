from __future__ import annotations

import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/151 Safari/537.36 SentinelaIA/1.0"


def fetch_article(url: str) -> str:
    response = requests.get(
        url,
        timeout=30,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9"},
    )
    response.raise_for_status()
    response.encoding = response.encoding or response.apparent_encoding or "utf-8"
    return response.text


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _is_question(text: str) -> bool:
    t = _clean(text)
    if not t.endswith("?"):
        return False
    return len(t) >= 12 and len(t) <= 500


def _numero_pergunta(text: str) -> tuple[str | None, str]:
    t = _clean(text)
    m = re.match(r"^(\d+(?:-\d+)?)\.?\s+(.+)$", t)
    if m:
        return m.group(1), m.group(2).strip()
    return None, t


def parse_article(html: str, url: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")

    # Remove elementos que poluem o conteúdo.
    for tag in soup(["script", "style", "noscript", "svg", "form"]):
        tag.decompose()

    title = ""
    h1 = soup.find("h1")
    if h1:
        title = _clean(h1.get_text(" ", strip=True))
    if not title:
        meta = soup.find("meta", attrs={"property": "og:title"})
        title = _clean(meta.get("content", "")) if meta else ""

    texto_total = _clean(soup.get_text(" ", strip=True))
    semana = ""
    m_semana = re.search(r"\b(\d{1,2}\s*(?:-|–|—)\s*\d{1,2}\s+de\s+[A-Za-zçãõéúíóô]+\s+de\s+\d{4})\b", texto_total, re.I)
    if m_semana:
        semana = _clean(m_semana.group(1))

    referencia = ""
    m_ref = re.search(r"w\d{2}\s+[a-zçãõéúíóô]+\s+p{1,2}\.\s*\d+(?:-\d+)?", texto_total, re.I)
    if m_ref:
        referencia = _clean(m_ref.group(0))

    objetivo = ""
    for tag in soup.find_all(string=re.compile(r"^OBJETIVO$", re.I)):
        parent = tag.parent
        if parent:
            nxt = parent.find_next()
            if nxt:
                cand = _clean(nxt.get_text(" ", strip=True))
                if cand and cand.lower() != "objetivo":
                    objetivo = cand
                    break

    # Imagens relevantes do artigo.
    imagens = []
    for img in soup.find_all("img", src=True):
        src = urljoin(url, img.get("src", ""))
        alt = _clean(img.get("alt", ""))
        if not src.startswith(("http://", "https://")):
            continue
        if any(x in src.lower() for x in ("logo", "icon", "favicon", "sprite")):
            continue
        item = {"url": src, "alt": alt}
        if item not in imagens:
            imagens.append(item)

    # Extrai parágrafos e perguntas preservando ordem aproximada.
    items = []
    seen = set()
    containers = soup.find_all(["p", "li", "div"])
    for tag in containers:
        text = _clean(tag.get_text(" ", strip=True))
        if not text or len(text) < 2 or len(text) > 1500:
            continue
        # Evita divs que apenas repetem muitos descendentes.
        child_texts = [_clean(c.get_text(" ", strip=True)) for c in tag.find_all(recursive=False) if c.name in {"p", "li"}]
        if tag.name == "div" and child_texts and len(child_texts) > 0:
            continue
        if text in seen:
            continue

        numero, corpo = _numero_pergunta(text)
        pergunta = _is_question(corpo)
        if pergunta:
            seen.add(text)
            items.append({"numero": numero, "pergunta": corpo, "paragrafo": "", "imagem": None, "tipo": "pergunta"})
            continue

        # Parágrafos numerados do artigo.
        if numero and len(corpo) > 30:
            # Evita itens que sejam menus, rodapés ou cabeçalhos.
            if not any(x in corpo.lower() for x in ("opções de download", "compartilhar", "reproduzir", "leia em")):
                seen.add(text)
                items.append({"numero": numero, "pergunta": "", "paragrafo": corpo, "imagem": None, "tipo": "paragrafo"})

    # Fallback: perguntas que aparecem como texto sem um container simples.
    if not any(i["tipo"] == "pergunta" for i in items):
        for txt in soup.stripped_strings:
            t = _clean(txt)
            if _is_question(t):
                numero, corpo = _numero_pergunta(t)
                if corpo not in {i["pergunta"] for i in items}:
                    items.append({"numero": numero, "pergunta": corpo, "paragrafo": "", "imagem": None, "tipo": "pergunta"})

    # Ordena por número quando possível, mantendo perguntas/parágrafos próximos.
    def chave(item):
        n = item.get("numero")
        if not n:
            return (9999, 9999)
        m = re.match(r"(\d+)(?:-(\d+))?", str(n))
        return (int(m.group(1)), int(m.group(2) or m.group(1))) if m else (9999, 9999)

    items.sort(key=chave)

    # Liga imagens por proximidade de parágrafo quando possível.
    for img in soup.find_all("img", src=True):
        src = urljoin(url, img.get("src", ""))
        if not src.startswith(("http://", "https://")):
            continue
        parent_text = _clean(img.parent.get_text(" ", strip=True)) if img.parent else ""
        for item in items:
            if item["paragrafo"] and parent_text and item["paragrafo"][:60] in parent_text:
                item["imagem"] = src
                break

    fonte = "wol.jw.org" if "wol.jw.org" in urlparse_host(url) else "jw.org"
    return {
        "titulo": title,
        "semana": semana,
        "referencia": referencia,
        "objetivo": objetivo,
        "items": items,
        "imagens": imagens,
        "fonte": fonte,
    }


def urlparse_host(url: str) -> str:
    from urllib.parse import urlparse
    return (urlparse(url).hostname or "").lower()
