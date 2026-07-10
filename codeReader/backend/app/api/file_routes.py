"""HTTP-эндпоинты для ручной отладки: decode через multipart-файл."""

import asyncio
from functools import partial
from typing import Literal, Optional

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.api.dependencies import code_reader_service, decode_executor
from app.api.mappers import to_decode_response
from app.api.schemas import DecodeResponse, DecodeVisualsResponse
from app.runtime import get_application_id


router = APIRouter(tags=["debug"])


def _is_image_upload(file: UploadFile) -> bool:
    if file.content_type and file.content_type.startswith("image/"):
        return True
    filename = (file.filename or "").lower()
    return filename.endswith((".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"))


async def _read_uploaded_image(file: UploadFile) -> bytes:
    if not _is_image_upload(file):
        raise HTTPException(status_code=400, detail="Uploaded file must be an image")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    return content


def _decode_uploaded_bytes(
    content: bytes,
    kind_filter: str,
    formats: Optional[list[str]],
    try_harder: bool,
    use_opencv_qr_fallback: bool,
):
    return code_reader_service.decode_bytes(
        content,
        kind_filter=kind_filter,
        formats=formats,
        try_harder=try_harder,
        use_opencv_qr_fallback=use_opencv_qr_fallback,
    )


def _decode_uploaded_with_visuals(
    content: bytes,
    kind_filter: str,
    formats: Optional[list[str]],
    try_harder: bool,
    use_opencv_qr_fallback: bool,
    include_visual: bool,
    preview_max_width: int,
    image_format: str,
):
    result = code_reader_service.decode_bytes(
        content,
        kind_filter=kind_filter,
        formats=formats,
        try_harder=try_harder,
        use_opencv_qr_fallback=use_opencv_qr_fallback,
    )
    if not include_visual:
        return result, None, None

    array = np.frombuffer(content, dtype=np.uint8)
    bgr = cv2.imdecode(array, cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError("failed to decode uploaded image bytes")

    annotated = code_reader_service.build_annotated_preview(
        bgr,
        result.symbols,
        preview_max_width=preview_max_width if preview_max_width > 0 else None,
    )
    annotated_b64, media_type = code_reader_service.encode_preview_b64(
        annotated,
        image_format=image_format,
    )
    return result, annotated_b64, media_type


@router.post("/decode", response_model=DecodeResponse)
async def decode_image(
    file: UploadFile = File(...),
    product_type: str = Form("default"),
    kind_filter: Literal["all", "qr", "barcode", "matrix"] = Form("all"),
    try_harder: bool = Form(False),
    use_opencv_qr_fallback: bool = Form(True),
    formats: Optional[str] = Form(None),
) -> DecodeResponse:
    """POST /decode — быстрый decode без картинки (только JSON + координаты)."""
    _ = product_type
    content = await _read_uploaded_image(file)
    parsed_formats = [item.strip() for item in formats.split(",")] if formats else None
    try:
        result = await asyncio.get_running_loop().run_in_executor(
            decode_executor,
            partial(
                _decode_uploaded_bytes,
                content,
                kind_filter,
                parsed_formats,
                try_harder,
                use_opencv_qr_fallback,
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return to_decode_response(result, get_application_id())


@router.post("/decode-visuals", response_model=DecodeVisualsResponse)
async def decode_image_with_visuals(
    file: UploadFile = File(...),
    product_type: str = Form("default"),
    kind_filter: Literal["all", "qr", "barcode", "matrix"] = Form("all"),
    try_harder: bool = Form(False),
    use_opencv_qr_fallback: bool = Form(True),
    formats: Optional[str] = Form(None),
    include_visual: bool = Form(True),
    preview_max_width: int = Form(1280),
    image_format: Literal["jpeg", "png"] = Form("jpeg"),
) -> DecodeVisualsResponse:
    """POST /decode-visuals — decode + превью с разметкой (отладка UI, не для конвейера)."""
    _ = product_type
    content = await _read_uploaded_image(file)
    parsed_formats = [item.strip() for item in formats.split(",")] if formats else None
    try:
        result, annotated_b64, media_type = await asyncio.get_running_loop().run_in_executor(
            decode_executor,
            partial(
                _decode_uploaded_with_visuals,
                content,
                kind_filter,
                parsed_formats,
                try_harder,
                use_opencv_qr_fallback,
                include_visual,
                preview_max_width,
                image_format,
            ),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    response = to_decode_response(result, get_application_id())
    return DecodeVisualsResponse(
        **response.model_dump(),
        annotated_image_b64=annotated_b64,
        annotated_image_media_type=media_type,
        visual_generated=annotated_b64 is not None,
    )
