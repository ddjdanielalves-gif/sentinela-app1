# Sentinela IA

API FastAPI para localizar automaticamente o estudo de A Sentinela da semana, extrair o conteúdo do artigo e, opcionalmente, gerar respostas parafraseadas com Gemini.

## Como a localização funciona

1. **JW.org** é a fonte principal.
2. O sistema testa as edições próximas da data informada.
3. Dentro de cada edição, procura os blocos que identificam a semana do estudo e o link do artigo.
4. Se o JW.org não localizar o estudo, o sistema tenta a **Biblioteca On-line da Torre de Vigia (WOL)** usando a busca interna.
5. A URL encontrada é validada e enviada ao parser.

A busca não depende do título do artigo nem de uma URL fixa de artigo. Isso reduz a fragilidade quando o título muda ou quando o site altera a estrutura da URL.

## Endpoints

- `GET /` — status e versão.
- `GET /health` — health check do Render.
- `GET /artigo` — encontra automaticamente o estudo da data atual.
- `GET /artigo?data=2026-08-24` — encontra o estudo que cobre essa data.
- `GET /artigo?url=https://www.jw.org/...` — processa uma URL manual.
- `GET /semana` — atalho para localização automática; por padrão tenta gerar respostas com Gemini.
- `GET /semana?data=2026-08-24&com_respostas=false` — localização sem Gemini.

## Render

Build command:

```text
pip install -r requirements.txt
```

Start command:

```text
uvicorn main:app --host 0.0.0.0 --port $PORT
```

Health check:

```text
/health
```

Configure `GEMINI_API_KEY` em **Environment** no Render se quiser respostas automáticas.

## Teste rápido

Depois do deploy, abra:

```text
https://SEU-ENDERECO.onrender.com/docs
```

E teste:

```text
GET /artigo?data=2026-08-24&com_respostas=false
```

## Observação

O projeto foi estruturado para que a parte mais frágil — descobrir qual artigo corresponde à semana — fique isolada em `app/services/article_finder.py`. Se JW.org ou WOL mudarem a marcação HTML, esse é o primeiro arquivo a ajustar.
