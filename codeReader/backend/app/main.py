import json
import logging

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from app.api.routes import router
from app.runtime import get_application_id

LOG = logging.getLogger("uvicorn.error")

OPENAPI_DESCRIPTION = """
Сервис поиска и чтения **QR-кодов и штрихкодов** на отдельных фото.

### Как тестировать

1. **Swagger UI** — этот документ (`/docs`): загрузите фото через `POST /decode` или `/decode-visuals`.
2. **Веб-форма** — [/test-ui](/test-ui): загрузка файла + превью с рамками в браузере.
3. **SHM** — `POST /decode-shm` для интеграции с оркестратором (не тестируется через upload в Swagger).

### Эндпоинты

| Группа | Путь | Назначение |
|--------|------|------------|
| debug | `/decode`, `/decode-visuals` | тест с файлом |
| shm | `/decode-shm`, `/decode-shm-visuals` | продакшен через shared memory |
| test-ui | `/test-ui` | простая форма в браузере |
"""

app = FastAPI(
    title="Code Reader API",
    version="0.1.0",
    description=OPENAPI_DESCRIPTION,
    openapi_tags=[
        {"name": "health", "description": "Проверка что сервис жив."},
        {"name": "debug", "description": "Тест с загрузкой файла (multipart). Удобно через Swagger."},
        {"name": "shm", "description": "Продакшен: фото из shared memory."},
        {"name": "test-ui", "description": "Веб-форма для быстрого теста с превью."},
    ],
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/", include_in_schema=False)
async def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    raw_body = await request.body()
    body_text = ""
    if raw_body:
        try:
            body_text = raw_body.decode("utf-8", errors="replace")
        except Exception:
            body_text = str(raw_body)
    if len(body_text) > 4000:
        body_text = body_text[:4000] + "..."
    LOG.error(
        "validation_422 path=%s detail=%s body=%s",
        request.url.path,
        exc.errors(),
        body_text,
    )
    return JSONResponse(status_code=422, content={"detail": exc.errors()})


@app.middleware("http")
async def add_application_id_to_json(request: Request, call_next) -> Response:
    response = await call_next(request)
    content_type = response.headers.get("content-type", "")
    if not content_type.startswith("application/json"):
        return response

    body = b""
    async for chunk in response.body_iterator:
        body += chunk

    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception:
        return Response(
            content=body,
            status_code=response.status_code,
            headers={k: v for k, v in response.headers.items() if k.lower() != "content-length"},
            media_type="application/json",
        )

    if isinstance(payload, dict):
        payload.setdefault("detector_id", get_application_id())
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    return Response(
        content=body,
        status_code=response.status_code,
        headers={k: v for k, v in response.headers.items() if k.lower() != "content-length"},
        media_type="application/json",
    )


@app.get("/health", tags=["health"])
async def health() -> dict:
    """GET /health — общий liveness."""
    return {
        "status": "ok",
        "service": "codeReader",
        "detector_id": get_application_id(),
    }
