# codeReader — руководство по API

Модуль для поиска и декодирования QR-кодов и штрихкодов на **отдельных фото** (не видеопоток).

## Архитектура

```
Оркестратор → пишет фото в SHM → POST /decode-shm → JSON с кодами
                     ↑
              shm_io (один BGR-снимок на запрос)
```

- **Продакшен:** `POST /decode-shm` — одно фото BGR из SHM (как в `analisSurface`)
- **Отладка:** `POST /decode` — multipart upload

### Поток на конвейере (snapshot)

1. Камера/оркестратор делает **снимок** и записывает его в SHM-буфер
2. HTTP-запрос с метаданными: `shm_name`, `width`, `height`, `stride`
3. `codeReader` копирует буфер, декодирует коды, отдаёт ответ
4. Следующее изделие — новый снимок, новый запрос (стрим не держится)

## Поддерживаемые форматы

| kind | Примеры format |
|------|----------------|
| `qr` | QRCODE |
| `barcode` | EAN13, EAN8, CODE128, CODE39, UPCA, ITF, … |
| `matrix` | DATAMATRIX, PDF417, AZTEC |

## Производительность: результат vs картинка

**Главная идея:** координаты кодов уже есть в быстром JSON — картинка нужна только когда хотите показать оператору.

| Эндпоинт | Скорость | Что возвращает | Когда использовать |
|----------|----------|----------------|-------------------|
| `POST /decode-shm` | **быстро** | JSON + `rect` + `polygon` | конвейер, каждый снимок |
| `POST /decode-shm-visuals` | медленнее | JSON + фото в **отдельном SHM** | отладка, UI-превью по запросу |
| `POST /decode` | быстро | JSON (multipart, тест) | ручная проверка без SHM |
| `POST /decode-visuals` | медленнее | JSON + base64 JPEG | только локальная отладка |

### Быстрый путь (конвейер)

`POST /decode-shm` **не отдаёт фото** — только координаты. UI может нарисовать рамки сам по `rect`/`polygon` без лишней передачи изображения.

### Путь с разметкой (без замедления JSON)

`POST /decode-shm-visuals` пишет аннотированное фото в **отдельный SHM-буфер**, а в HTTP-ответе — только метаданные (`path`, `width`, `height`). Base64 в JSON не используется.

```json
{
  "product_type": "item-001",
  "shm_name": "iml_cam_0",
  "width": 1920,
  "height": 1080,
  "annotated_image_u8_output_path": "code_reader_preview_0",
  "preview_max_width": 1280,
  "decode_options": { "kind_filter": "all" }
}
```

- `preview_max_width: 1280` — уменьшает превью перед записью (быстрее, меньше память)
- `0` — полный размер
- без `annotated_image_u8_output_path` — работает как `/decode-shm` (только JSON)

На фото рисуются:
- **зелёный** — QR
- **оранжевый** — штрихкод
- **фиолетовый** — matrix (DataMatrix и т.п.)
- подпись: тип, формат и payload

## POST /decode-shm

Тело JSON (`ShmFrameRequest`):

```json
{
  "product_type": "item-001",
  "shm_name": "iml_cam_0",
  "width": 1920,
  "height": 1080,
  "stride": 5760,
  "shm_offset": 0,
  "decode_options": {
    "kind_filter": "all",
    "try_harder": false,
    "use_opencv_qr_fallback": true,
    "formats": null
  }
}
```

Ответ:

```json
{
  "found": true,
  "count": 1,
  "symbols": [
    {
      "payload": "SN-123456",
      "format": "QRCODE",
      "kind": "qr",
      "rect": { "x": 100, "y": 200, "width": 180, "height": 180 },
      "polygon": [[100, 200], [280, 210], [275, 380], [95, 370]],
      "orientation": 0
    }
  ],
  "passes_used": 1,
  "detector_id": "code-reader-abc123"
}
```

### decode_options

| Поле | Тип | Описание |
|------|-----|----------|
| `kind_filter` | `all \| qr \| barcode \| matrix` | фильтр после декодирования |
| `formats` | `list[str] \| null` | ограничить pyzbar (например `["QRCODE", "EAN13"]`) |
| `try_harder` | `bool` | дополнительные проходы (adaptive, Otsu, upscale 2x, sharpen) |
| `use_opencv_qr_fallback` | `bool` | резервный QR-детектор OpenCV |

## POST /decode-shm-visuals

Как `/decode-shm`, плюс опционально аннотированное фото в SHM (см. раздел «Производительность» выше).

## POST /decode (multipart)

| Поле | Тип | Описание |
|------|-----|----------|
| `file` | image | PNG/JPEG/BMP/… |
| `product_type` | str | метка изделия (для трассировки) |
| `kind_filter` | str | `all`, `qr`, `barcode`, `matrix` |
| `try_harder` | bool | усиленный поиск |
| `formats` | str | через запятую, напр. `QRCODE,EAN13` |

## POST /decode-visuals (multipart, отладка)

Как `/decode`, но ещё возвращает JPEG/PNG с рамками в `annotated_image_b64`.

| Поле | По умолчанию | Описание |
|------|--------------|----------|
| `include_visual` | `true` | `false` = только JSON (как `/decode`) |
| `preview_max_width` | `1280` | уменьшить превью, `0` = полный размер |
| `image_format` | `jpeg` | `jpeg` быстрее и меньше, чем `png` |

## Health

- `GET /health` — общий liveness
- `GET /detector/health` — контракт оркестратора (`service=codeReader`)

## Запуск

```powershell
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Рекомендуемый порт для интеграции: **8010** (не пересекается с analisSurface `8000`).

## Связь с analisSurface

Оба модуля:

- читают BGR из SHM через одинаковый `shm_io`
- возвращают `detector_id` в JSON
- выполняют CPU-работу в `ThreadPoolExecutor`

Типичный сценарий на конвейере:

1. Камера пишет кадр в SHM
2. `codeReader` → `/decode-shm` → серийный номер / артикул
3. `analisSurface` → `/inspect-shm` → вердикт ГОДЕН/БРАК по `product_type`
