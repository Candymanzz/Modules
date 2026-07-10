"""Pydantic-модели HTTP API codeReader."""

from typing import Literal, Optional

from pydantic import BaseModel, Field


class SymbolRectResponse(BaseModel):
    x: int
    y: int
    width: int
    height: int


class DecodedSymbolResponse(BaseModel):
    payload: str
    format: str
    kind: Literal["qr", "barcode", "matrix", "unknown"]
    rect: SymbolRectResponse
    polygon: list[tuple[int, int]] = Field(default_factory=list)
    orientation: Optional[int | str] = None


class DecodeResponse(BaseModel):
    found: bool
    count: int
    symbols: list[DecodedSymbolResponse] = Field(default_factory=list)
    passes_used: int
    detector_id: str


class ShmImageOutput(BaseModel):
    path: str
    width: int
    height: int
    stride: int
    channels: int
    dtype: str = "uint8"


class DecodeOptions(BaseModel):
    """Параметры поиска/декодирования."""

    kind_filter: Literal["all", "qr", "barcode", "matrix"] = "all"
    formats: Optional[list[str]] = None
    try_harder: bool = False
    use_opencv_qr_fallback: bool = True


class ShmFrameRequest(BaseModel):
    """Вход для /decode-shm: BGR-кадр в shared memory."""

    product_type: str
    shm_name: str
    width: int
    height: int
    stride: Optional[int] = None
    shm_offset: int = 0
    detector_id: Optional[str] = None
    decode_options: DecodeOptions = Field(default_factory=DecodeOptions)

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "product_type": "test-item",
                    "shm_name": "iml_cam_0",
                    "width": 1920,
                    "height": 1080,
                    "stride": 5760,
                    "shm_offset": 0,
                    "decode_options": {
                        "kind_filter": "all",
                        "try_harder": False,
                        "use_opencv_qr_fallback": True,
                    },
                }
            ]
        }
    }


class ShmDecodeVisualsRequest(ShmFrameRequest):
    """Вход /decode-shm-visuals: кадр + опционально аннотированное фото в SHM."""

    annotated_image_u8_output_path: Optional[str] = None
    preview_max_width: Optional[int] = Field(
        default=1280,
        description="Уменьшить превью перед записью в SHM (быстрее, меньше буфер). 0 = без ресайза.",
    )


class ShmDecodeVisualsResponse(DecodeResponse):
    annotated_image_u8: Optional[ShmImageOutput] = None
    visual_generated: bool = False


class DecodeVisualsResponse(DecodeResponse):
    """Ответ /decode-visuals — JSON + base64-превью (только для отладки)."""

    annotated_image_b64: Optional[str] = None
    annotated_image_media_type: Optional[str] = None
    visual_generated: bool = False


class DetectorHealthResponse(BaseModel):
    status: str
    service: str
    detector_id: str
