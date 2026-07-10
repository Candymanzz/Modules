"""Простая веб-страница для ручного теста decode-visuals (рядом со Swagger)."""

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["test-ui"])


TEST_UI_HTML = """<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8" />
  <title>codeReader — тест</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 24px; max-width: 1100px; }
    .row { display: flex; gap: 24px; flex-wrap: wrap; align-items: flex-start; }
    img { max-width: 100%; border: 1px solid #ccc; border-radius: 8px; }
    pre { background: #f6f8fa; padding: 12px; border-radius: 8px; overflow: auto; }
    button { padding: 10px 16px; cursor: pointer; }
    a { color: #0969da; }
  </style>
</head>
<body>
  <h1>codeReader — ручной тест</h1>
  <p>
    Swagger: <a href="/docs" target="_blank">/docs</a> |
    ReDoc: <a href="/redoc" target="_blank">/redoc</a> |
    OpenAPI JSON: <a href="/openapi.json" target="_blank">/openapi.json</a>
  </p>
  <p>Загрузите фото с QR или штрихкодом — увидите JSON и превью с разметкой.</p>
  <form id="form">
    <input type="file" id="file" accept="image/*" required />
    <label><input type="checkbox" id="tryHarder" /> try_harder</label>
    <button type="submit">Декодировать</button>
  </form>
  <p id="status"></p>
  <div class="row">
    <div>
      <h3>Превью с разметкой</h3>
      <img id="preview" alt="preview" hidden />
    </div>
    <div style="flex:1; min-width: 320px;">
      <h3>JSON</h3>
      <pre id="json">{}</pre>
    </div>
  </div>
  <script>
    const form = document.getElementById("form");
    const statusEl = document.getElementById("status");
    const preview = document.getElementById("preview");
    const jsonEl = document.getElementById("json");

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const file = document.getElementById("file").files[0];
      if (!file) return;

      statusEl.textContent = "Обработка...";
      preview.hidden = true;

      const body = new FormData();
      body.append("file", file);
      body.append("product_type", "swagger-test");
      body.append("kind_filter", "all");
      body.append("try_harder", document.getElementById("tryHarder").checked ? "true" : "false");
      body.append("include_visual", "true");
      body.append("preview_max_width", "1280");
      body.append("image_format", "jpeg");

      try {
        const response = await fetch("/decode-visuals", { method: "POST", body });
        const contentType = response.headers.get("content-type") || "";
        let data;
        if (contentType.includes("application/json")) {
          data = await response.json();
        } else {
          const text = await response.text();
          jsonEl.textContent = text.slice(0, 8000);
          statusEl.textContent = "Ошибка " + response.status + " (ответ не JSON)";
          return;
        }
        jsonEl.textContent = JSON.stringify(data, null, 2);
        if (!response.ok) {
          statusEl.textContent = "Ошибка " + response.status;
          return;
        }
        if (data.annotated_image_b64) {
          preview.src = "data:" + (data.annotated_image_media_type || "image/jpeg") +
            ";base64," + data.annotated_image_b64;
          preview.hidden = false;
        }
        statusEl.textContent = data.found
          ? ("Найдено кодов: " + data.count)
          : "Коды не найдены";
      } catch (error) {
        statusEl.textContent = "Ошибка: " + error;
      }
    });
  </script>
</body>
</html>
"""


@router.get("/test-ui", response_class=HTMLResponse, include_in_schema=True)
async def test_ui() -> HTMLResponse:
    """Открыть в браузере для быстрого теста загрузки фото с QR/штрихкодом."""
    return HTMLResponse(TEST_UI_HTML)
