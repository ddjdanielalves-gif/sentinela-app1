from __future__ import annotations

import json
import os


def gerar_respostas(artigo: dict) -> list[dict]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY não configurada.")

    from google import genai

    client = genai.Client(api_key=api_key)
    modelo = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    perguntas = [i for i in artigo.get("items", []) if i.get("tipo") == "pergunta" or i.get("pergunta")]
    contexto = []
    for item in artigo.get("items", []):
        contexto.append({
            "numero": item.get("numero"),
            "pergunta": item.get("pergunta", ""),
            "paragrafo": item.get("paragrafo", ""),
        })

    prompt = f"""
Você é um assistente para estudo de A Sentinela das Testemunhas de Jeová.

Artigo: {artigo.get('titulo','')}
Semana: {artigo.get('semana','')}

Use SOMENTE o conteúdo do artigo fornecido abaixo para elaborar respostas curtas,
claras e parafraseadas às perguntas. Não invente informações. Não acrescente
ensinamentos que não estejam sustentados pelo texto. Quando uma pergunta for
composta por itens (a), (b), etc., responda de forma organizada.

Retorne SOMENTE JSON válido no formato:
[{{"numero":"1","resposta":"..."}}]

Conteúdo:
{json.dumps(contexto, ensure_ascii=False)}
"""

    response = client.models.generate_content(model=modelo, contents=prompt)
    text = (response.text or "").strip()
    text = text.removeprefix("```json").removesuffix("```").strip()
    data = json.loads(text)
    if not isinstance(data, list):
        raise RuntimeError("O Gemini retornou um formato diferente do esperado.")
    return data
