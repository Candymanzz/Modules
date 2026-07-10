# codeReader

Python-модуль для **поиска и чтения QR-кодов и штрихкодов** на отдельных фото.

**Не видеопоток:** на каждый запрос оркестратор кладёт одно изображение в shared memory и вызывает `POST /decode-shm`. Сервис читает снимок, декодирует коды и возвращает JSON.

Сервис оформлен по тому же паттерну, что и `analisSurface` из `defect-detector-v3`: FastAPI + uvicorn, SHM для конвейера, multipart только для отладки.

## Почему один модуль, а не два

QR и линейные штрихкоды эффективно объединены:

- **pyzbar (ZBar)** находит и декодирует оба типа за один проход по изображению
- общий пайплайн: BGR → grayscale → (опционально) preprocessing → decode
- один HTTP-сервис проще интегрировать в оркестратор

Фильтрация по типу доступна через `kind_filter`: `all`, `qr`, `barcode`, `matrix`.

## Быстрый старт

```powershell
cd d:\GitHubPj\Modules\codeReader\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File ..\scripts\setup_native.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

На новом устройстве после `git clone` достаточно `pip install` и **`setup_native`** — DLL уже в репозитории (`native/win64/`), качать из интернета не нужно.

Проверка:

```powershell
curl http://127.0.0.1:8010/health
curl http://127.0.0.1:8010/detector/health
```

## Windows: ZBar (offline)

`pyzbar` на Windows нуждается в **`libzbar-64.dll`** и **`libiconv.dll`**. Оба файла лежат в репозитории:

```
codeReader/native/win64/
  libzbar-64.dll
  libiconv.dll
```

После `pip install` один раз запустите установку в venv:

```powershell
powershell -ExecutionPolicy Bypass -File ..\scripts\setup_native.ps1
# или
python ..\scripts\setup_native.py
```

Скрипт копирует DLL в `site-packages/pyzbar/`, откуда их подхватывает `pyzbar`.

## Тестирование (Swagger)

После запуска сервера откройте в браузере:

| URL | Что это |
|-----|---------|
| http://127.0.0.1:8010/ | редирект на Swagger |
| http://127.0.0.1:8010/docs | **Swagger UI** — интерактивные запросы |
| http://127.0.0.1:8010/redoc | ReDoc — документация |
| http://127.0.0.1:8010/test-ui | форма: загрузить фото → увидеть JSON + превью с рамками |

### Быстрый тест через Swagger

1. Запустите сервер (см. «Быстрый старт»).
2. Откройте `/docs`.
3. Разверните **`debug`** → `POST /decode-visuals`.
4. Нажмите **Try it out**.
5. Загрузите фото с QR или штрихкодом в поле `file`.
6. **Execute** — в ответе будет JSON и `annotated_image_b64`.

Для просмотра картинки удобнее `/test-ui` — там превью показывается сразу.

### Быстрый тест через curl

```powershell
curl -X POST "http://127.0.0.1:8010/decode-visuals" `
  -F "file=@C:\path\to\photo.jpg" `
  -F "kind_filter=all"
```

## API (кратко)

| Метод | Путь | Назначение |
|-------|------|------------|
| GET | `/health`, `/detector/health` | liveness |
| POST | `/decode-shm` | **быстро:** JSON + координаты кодов |
| POST | `/decode-shm-visuals` | JSON + фото с разметкой в SHM (не в JSON) |
| POST | `/decode` | decode из файла (отладка) |
| POST | `/decode-visuals` | decode + base64-превью (только отладка) |

**Конвейер:** используйте `/decode-shm` на каждый снимок. `/decode-shm-visuals` — только когда нужно показать оператору фото с рамками.

Подробнее: [docs/GUIDE.md](docs/GUIDE.md)

## Интеграция с defect-detector-v3

1. Добавить autostart в `config/blocks/01-core.yaml` (порт `8010`)
2. Java-адаптер по образцу `AnalisSurfaceHttpBinaryRpcSupervisor`
3. Вызывать `POST /decode-shm` с тем же `ShmFrameRequest`, что и для `analisSurface`

## Переменные окружения

| Переменная | По умолчанию | Описание |
|------------|--------------|----------|
| `PYTHON_APP_ID` / `DETECTOR_ID` | auto | ID инстанса для оркестратора |
| `CODE_READER_WORKERS` | `8` | потоки для decode (1–32) |
