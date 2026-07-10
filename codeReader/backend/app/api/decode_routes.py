"""Декодирование QR/штрихкодов на отдельном фото из shared memory (не видеопоток)."""

import asyncio
from functools import partial

import numpy as np
from fastapi import APIRouter, HTTPException

from app.api.dependencies import code_reader_service, decode_executor
from app.api.mappers import to_decode_response
from app.api.schemas import (
    DecodeResponse,
    DetectorHealthResponse,
    ShmDecodeVisualsRequest,
    ShmDecodeVisualsResponse,
    ShmFrameRequest,
    ShmImageOutput,
)
from app.runtime import get_application_id
from app.services.shm_io import open_bgr_shm_frame, write_u8_image_to_shm


router = APIRouter(tags=["shm"])


def _copy_shm_bgr_frame(payload: ShmFrameRequest) -> np.ndarray:
    with open_bgr_shm_frame(
        shm_name=payload.shm_name,
        width=payload.width,
        height=payload.height,
        stride=payload.stride,
        shm_offset=payload.shm_offset,
    ) as bgr_frame:
        return np.array(bgr_frame, copy=True)


def _decode_frame(payload: ShmFrameRequest):
    frame = _copy_shm_bgr_frame(payload)
    options = payload.decode_options
    return code_reader_service.decode_bgr(
        frame,
        kind_filter=options.kind_filter,
        formats=options.formats,
        try_harder=options.try_harder,
        use_opencv_qr_fallback=options.use_opencv_qr_fallback,
    )


def _decode_frame_with_visuals(payload: ShmDecodeVisualsRequest):
    frame = _copy_shm_bgr_frame(payload)
    options = payload.decode_options
    result = code_reader_service.decode_bgr(
        frame,
        kind_filter=options.kind_filter,
        formats=options.formats,
        try_harder=options.try_harder,
        use_opencv_qr_fallback=options.use_opencv_qr_fallback,
    )
    annotated_output = None
    if payload.annotated_image_u8_output_path:
        max_width = payload.preview_max_width or 0
        annotated = code_reader_service.build_annotated_preview(
            frame,
            result.symbols,
            preview_max_width=max_width if max_width > 0 else None,
        )
        info = write_u8_image_to_shm(payload.annotated_image_u8_output_path, annotated)
        annotated_output = ShmImageOutput(
            path=info.path,
            width=info.width,
            height=info.height,
            stride=info.stride,
            channels=info.channels,
            dtype=info.dtype,
        )
    return result, annotated_output


@router.get("/detector/health", response_model=DetectorHealthResponse)
async def detector_health() -> DetectorHealthResponse:
    """GET /detector/health — liveness для оркестратора."""
    return DetectorHealthResponse(
        status="ok",
        service="codeReader",
        detector_id=get_application_id(),
    )


@router.post("/decode-shm", response_model=DecodeResponse)
async def decode_shm(payload: ShmFrameRequest) -> DecodeResponse:
    """POST /decode-shm — поиск и чтение кодов на одном BGR-снимке из SHM."""
    try:
        result = await asyncio.get_running_loop().run_in_executor(
            decode_executor,
            partial(_decode_frame, payload),
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return to_decode_response(result, get_application_id())


@router.post("/decode-shm-visuals", response_model=ShmDecodeVisualsResponse)
async def decode_shm_visuals(payload: ShmDecodeVisualsRequest) -> ShmDecodeVisualsResponse:
    """POST /decode-shm-visuals — decode + опционально фото с разметкой в SHM (не в JSON)."""
    try:
        result, annotated_output = await asyncio.get_running_loop().run_in_executor(
            decode_executor,
            partial(_decode_frame_with_visuals, payload),
        )
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    response = to_decode_response(result, get_application_id())
    return ShmDecodeVisualsResponse(
        **response.model_dump(),
        annotated_image_u8=annotated_output,
        visual_generated=annotated_output is not None,
    )
