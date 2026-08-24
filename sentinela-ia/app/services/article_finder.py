from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta
from html import unescape
from urllib.parse import quote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/151 Safari/537.36 SentinelaIA/1.0"
)
TIMEOUT = 25

MESES = {
    1: "janeiro", 2: "fevereiro", 3: "março", 4: "abril", 5: "maio", 6: "junho",
    7: "julho", 8: "agosto", 9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro",
}
MESES_INV = {v: k for k, v in MESES.items()}

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.5"})


@dataclass
class Estudo:
    titulo: str
    url: str
    inicio: date
    fim: date
    fonte: str
    edicao: str

    def cobre(self, dia: date) -> bool:
        return self.inicio <= dia <= self.fim


def _get(url: str) -> str:
    response = SESSION.get(url, timeout=TIMEOUT, allow_redirects=True)
    response.raise_for_status()
    if not response.encoding:
        response.encoding = response.apparent_encoding or "utf-8"
    return response.text


def _normalizar(texto: str) -> str:
    texto = unescape(texto or "")
    return re.sub(r"\s+", " ", texto).strip()


def _slug_edicao(ano: int, mes: int) -> str:
    return f"https://www.jw.org/pt/biblioteca/revistas/sentinela-estudo-{MESES[mes]}-{ano}/"


def _datas_intervalo(texto: str, ano_padrao: int) -> tuple[date, date] | None:
    """Reconhece os formatos usados nas páginas do JW.org em PT-BR."""
    t = _normalizar(texto).lower()
    t = t.replace("–", "-").replace("—", "-").replace("−", "-")
    t = t.replace("º", "o").replace("°", "o")
    t = re.sub(r"\s+", " ", t)

    meses = "|".join(re.escape(m) for m in MESES.values())
    # Ex.: 24-30 de agosto de 2026
    m = re.search(rf"(\d{{1,2}})\s*-\s*(\d{{1,2}})\s+de\s+({meses})\s+(?:de\s+)?(\d{{4}})", t)
    if m:
        d1, d2, mes, ano = int(m.group(1)), int(m.group(2)), MESES_INV[m.group(3)], int(m.group(4))
        return date(ano, mes, d1), date(ano, mes, d2)

    # Ex.: 31 de agosto-6 de setembro de 2026
    m = re.search(rf"(\d{{1,2}})\s+de\s+({meses})\s*-\s*(\d{{1,2}})\s+de\s+({meses})\s+(?:de\s+)?(\d{{4}})", t)
    if m:
        d1, mes1, d2, mes2, ano = int(m.group(1)), MESES_INV[m.group(2)], int(m.group(3)), MESES_INV[m.group(4)], int(m.group(5))
        return date(ano, mes1, d1), date(ano, mes2, d2)

    # Ex.: 26 de outubro-1.º de novembro de 2026
    m = re.search(rf"(\d{{1,2}})\s+de\s+({meses})\s*-\s*(\d{{1,2}})\s*(?:o|1o|1º)?\s+de\s+({meses})\s+(?:de\s+)?(\d{{4}})", t)
    if m:
        d1, mes1, d2, mes2, ano = int(m.group(1)), MESES_INV[m.group(2)], int(m.group(3)), MESES_INV[m.group(4)], int(m.group(5))
        return date(ano, mes1, d1), date(ano, mes2, d2)

    # Ex.: 10-16 DE AGOSTO DE 2026 (sem "de" entre dias)
    m = re.search(rf"(\d{{1,2}})\s*-\s*(\d{{1,2}})\s+de\s+({meses})\s+de\s+(\d{{4}})", t)
    if m:
        d1, d2, mes, ano = int(m.group(1)), int(m.group(2)), MESES_INV[m.group(3)], int(m.group(4))
        return date(ano, mes, d1), date(ano, mes, d2)

    return None


def _extrair_estudos_jw(html: str, url_edicao: str) -> list[Estudo]:
    soup = BeautifulSoup(html, "html.parser")
    estudos: list[Estudo] = []

    # A página de edição contém blocos onde aparecem a faixa de datas, título e link.
    # Varremos todos os links e procuramos contexto textual próximo ao link.
    links = soup.find_all("a", href=True)
    vistos: set[str] = set()

    for link in links:
        href = urljoin(url_edicao, link.get("href", ""))
        titulo = _normalizar(link.get_text(" ", strip=True))
        if not titulo or len(titulo) < 8:
            continue
        if not href.startswith("https://www.jw.org/pt/"):
            continue
        if href.rstrip("/") == url_edicao.rstrip("/"):
            continue
        if "/biblioteca/revistas/sentinela-estudo-" not in href:
            continue

        # Caminhamos alguns ancestrais para achar o texto da semana.
        node = link
        contexto = ""
        for _ in range(6):
            node = node.parent
            if not node:
                break
            txt = _normalizar(node.get_text(" ", strip=True))
            if txt and len(txt) > len(contexto):
                contexto = txt
            if _datas_intervalo(txt, date.today().year):
                break

        intervalo = _datas_intervalo(contexto, date.today().year)
        if not intervalo:
            continue

        inicio, fim = intervalo
        chave = href.split("#", 1)[0]
        if chave in vistos:
            continue
        vistos.add(chave)
        estudos.append(Estudo(titulo=titulo, url=chave, inicio=inicio, fim=fim, fonte="jw.org", edicao=url_edicao))

    return estudos


def _candidatos_edicoes(data: date) -> list[tuple[int, int]]:
    # A edição pode ser publicada meses antes da semana. Testamos uma janela ampla.
    candidatos = []
    for desloc in range(-5, 3):
        ano = data.year
        mes = data.month + desloc
        while mes < 1:
            mes += 12
            ano -= 1
        while mes > 12:
            mes -= 12
            ano += 1
        candidatos.append((ano, mes))
    return candidatos


def _buscar_jw(data: date) -> Estudo | None:
    erros = []
    for ano, mes in _candidatos_edicoes(data):
        url = _slug_edicao(ano, mes)
        try:
            html = _get(url)
            estudos = _extrair_estudos_jw(html, url)
            for estudo in estudos:
                if estudo.cobre(data):
                    return estudo
        except Exception as exc:
            erros.append(f"{url}: {exc}")
    return None


def _extrair_resultados_wol(html: str, data: date) -> list[Estudo]:
    soup = BeautifulSoup(html, "html.parser")
    resultados: list[Estudo] = []
    vistos: set[str] = set()
    for a in soup.find_all("a", href=True):
        titulo = _normalizar(a.get_text(" ", strip=True))
        href = urljoin("https://wol.jw.org", a.get("href", ""))
        if not titulo or len(titulo) < 8:
            continue
        if not href.startswith("https://wol.jw.org/pt/wol/d/"):
            continue
        bloco = a.parent
        contexto = _normalizar(bloco.get_text(" ", strip=True)) if bloco else titulo
        if "A Sentinela" not in contexto and "Sentinela" not in contexto:
            # Procura no ancestral próximo.
            node = a
            for _ in range(5):
                node = node.parent
                if not node:
                    break
                contexto = _normalizar(node.get_text(" ", strip=True))
                if "A Sentinela" in contexto:
                    break
        if "A Sentinela" not in contexto and "Sentinela" not in contexto:
            continue
        intervalo = _datas_intervalo(contexto, data.year)
        if not intervalo:
            continue
        inicio, fim = intervalo
        if not (inicio <= data <= fim):
            continue
        if href in vistos:
            continue
        vistos.add(href)
        resultados.append(Estudo(titulo=titulo, url=href, inicio=inicio, fim=fim, fonte="wol.jw.org", edicao="WOL"))
    return resultados


def _buscar_wol(data: date) -> Estudo | None:
    # A busca interna do WOL é uma alternativa útil quando o HTML do JW.org mudar.
    consultas = [
        f'"{data.day}-{data.day + 6} de {MESES[data.month]} de {data.year}"',
        f'"{data.day}-{data.day + 6} de {MESES[data.month]}" "A Sentinela"',
        f'"{data.day}-{data.day + 6}" "A Sentinela (Estudo)"',
    ]
    for consulta in consultas:
        try:
            url = "https://wol.jw.org/pt/wol/s/r5/lp-t?q=" + quote(consulta)
            html = _get(url)
            encontrados = _extrair_resultados_wol(html, data)
            if encontrados:
                return encontrados[0]
        except Exception:
            continue
    return None


def encontrar_artigo_estudo_recente(data: date) -> dict:
    estudo = _buscar_jw(data)
    if estudo:
        return {
            "url": estudo.url,
            "titulo": estudo.titulo,
            "inicio": estudo.inicio.isoformat(),
            "fim": estudo.fim.isoformat(),
            "semana": f"{estudo.inicio.isoformat()} a {estudo.fim.isoformat()}",
            "fonte": estudo.fonte,
            "edicao": estudo.edicao,
            "metodo": "edicao_da_sentinela_jworg",
        }

    estudo = _buscar_wol(data)
    if estudo:
        return {
            "url": estudo.url,
            "titulo": estudo.titulo,
            "inicio": estudo.inicio.isoformat(),
            "fim": estudo.fim.isoformat(),
            "semana": f"{estudo.inicio.isoformat()} a {estudo.fim.isoformat()}",
            "fonte": estudo.fonte,
            "edicao": estudo.edicao,
            "metodo": "busca_interna_wol",
        }

    raise RuntimeError(
        f"Nenhum estudo encontrado para {data.isoformat()}. "
        "JW.org e WOL foram consultados. Verifique se a publicação já foi disponibilizada ou se houve mudança na estrutura dos sites."
    )
