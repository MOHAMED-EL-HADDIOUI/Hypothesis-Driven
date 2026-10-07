# Market Observatory

Functional static dashboard (no build step). Ships as an nginx image that
proxies `/v1` (REST + WebSocket) to the AgentMarket API service.

## Run with Docker Compose

```bash
# from the repo root
docker-compose up -d
# open http://localhost:3000
```

`docker-compose.yml` builds this directory into an nginx container that serves
`index.html` and proxies `/v1/*` to the `api` service, so the browser talks
same-origin (no `window.API_URL` needed).

## Run without Docker

```bash
uvicorn agentmarket.api.main:app --port 8000
python -m http.server -d dashboard 8080
# open http://localhost:8080 and set window.API_URL = "http://localhost:8000"
```

Pages/sections: skill prices, KPIs, auction inspector (replay any auction from
the WS tape sent by `GET /v1/stream` history), agents, event tape.
Tokens follow spec §12 (dark default, indigo accent, blue/orange pair).
A Next.js + ECharts port is deferred until the API stabilizes.
