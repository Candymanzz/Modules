"""Поиск и декодирование QR-кодов и штрихкодов в одном проходе (pyzbar + OpenCV)."""

from __future__ import annotations

from typing import Iterable, Optional

import cv2
import numpy as np
from pyzbar.pyzbar import ZBarSymbol, decode

try:
    from pylibdmtx.pylibdmtx import decode as dmtx_decode
except ImportError:  # pragma: no cover - optional dependency
    dmtx_decode = None

from app.services.code_reader_models import CodeKind, DecodeResult, DecodedSymbol, SymbolRect

QR_FORMATS = frozenset({"QRCODE"})
MATRIX_FORMATS = frozenset({"DATAMATRIX", "PDF417", "AZTEC", "MAXICODE"})
BARCODE_FORMATS = frozenset(
    {
        "EAN13",
        "EAN8",
        "UPCA",
        "UPCE",
        "CODE39",
        "CODE93",
        "CODE128",
        "ITF",
        "I25",
        "CODABAR",
        "RSS14",
        "RSS_EXPANDED",
    }
)

FORMAT_ALIASES = {
    "QR": "QRCODE",
    "QR_CODE": "QRCODE",
    "DATA_MATRIX": "DATAMATRIX",
    "PDF_417": "PDF417",
}

KIND_FILTERS = frozenset({"qr", "barcode", "matrix", "all"})


def _normalize_format(raw_format: str) -> str:
    normalized = raw_format.strip().upper().replace("-", "_")
    return FORMAT_ALIASES.get(normalized, normalized)


def _classify_kind(format_name: str) -> CodeKind:
    if format_name in QR_FORMATS:
        return "qr"
    if format_name in MATRIX_FORMATS:
        return "matrix"
    if format_name in BARCODE_FORMATS:
        return "barcode"
    return "unknown"


def _decode_payload(raw_bytes: bytes) -> str:
    for encoding in ("utf-8", "cp1251", "latin-1"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def _build_zbar_symbols(formats: Optional[Iterable[str]]) -> list[ZBarSymbol]:
    if not formats:
        return []

    symbols: list[ZBarSymbol] = []
    for item in formats:
        normalized = _normalize_format(item)
        if normalized == "QRCODE":
            symbols.append(ZBarSymbol.QRCODE)
            continue
        try:
            symbols.append(getattr(ZBarSymbol, normalized))
        except AttributeError:
            raise ValueError(f"unsupported barcode format: {item}") from None
    return symbols


def _scan_pyzbar(gray: np.ndarray, zbar_symbols: list[ZBarSymbol]) -> list[DecodedSymbol]:
    kwargs = {}
    if zbar_symbols:
        kwargs["symbols"] = zbar_symbols

    decoded = decode(gray, **kwargs)
    results: list[DecodedSymbol] = []
    for item in decoded:
        format_name = _normalize_format(item.type)
        polygon = tuple((point.x, point.y) for point in item.polygon)
        rect = item.rect
        results.append(
            DecodedSymbol(
                payload=_decode_payload(item.data),
                format=format_name,
                kind=_classify_kind(format_name),
                rect=SymbolRect(x=rect.left, y=rect.top, width=rect.width, height=rect.height),
                polygon=polygon,
                orientation=item.orientation,
            )
        )
    return results


def _scan_dmtx(gray: np.ndarray) -> list[DecodedSymbol]:
    if dmtx_decode is None:
        return []

    decoded = dmtx_decode(gray, timeout=500, max_count=32)
    results: list[DecodedSymbol] = []
    for item in decoded:
        rect = item.rect
        x, y, width, height = rect.left, rect.top, rect.width, rect.height
        polygon = ((x, y), (x + width, y), (x + width, y + height), (x, y + height))
        results.append(
            DecodedSymbol(
                payload=_decode_payload(item.data),
                format="DATAMATRIX",
                kind="matrix",
                rect=SymbolRect(x=x, y=y, width=width, height=height),
                polygon=polygon,
            )
        )
    return results


def _scan_opencv_qr(bgr: np.ndarray) -> list[DecodedSymbol]:
    detector = cv2.QRCodeDetector()
    ok, payloads, points, _ = detector.detectAndDecodeMulti(bgr)
    if not ok or payloads is None or points is None:
        return []

    results: list[DecodedSymbol] = []
    for payload, polygon_points in zip(payloads, points):
        if not payload:
            continue
        polygon = tuple((int(x), int(y)) for x, y in polygon_points)
        xs = [point[0] for point in polygon]
        ys = [point[1] for point in polygon]
        rect = SymbolRect(
            x=min(xs),
            y=min(ys),
            width=max(xs) - min(xs),
            height=max(ys) - min(ys),
        )
        results.append(
            DecodedSymbol(
                payload=payload,
                format="QRCODE",
                kind="qr",
                rect=rect,
                polygon=polygon,
            )
        )
    return results


def _dedupe_symbols(symbols: Iterable[DecodedSymbol]) -> tuple[DecodedSymbol, ...]:
    unique: dict[tuple[str, str], DecodedSymbol] = {}
    for symbol in symbols:
        key = (symbol.format, symbol.payload)
        current = unique.get(key)
        if current is None:
            unique[key] = symbol
            continue
        current_area = current.rect.width * current.rect.height
        symbol_area = symbol.rect.width * symbol.rect.height
        if symbol_area < current_area:
            unique[key] = symbol
    return tuple(unique.values())


def _filter_by_kind(
    symbols: Iterable[DecodedSymbol],
    kind_filter: str,
) -> tuple[DecodedSymbol, ...]:
    if kind_filter == "all":
        return tuple(symbols)
    return tuple(symbol for symbol in symbols if symbol.kind == kind_filter)


def _preprocess_variants(bgr: np.ndarray, try_harder: bool) -> list[tuple[str, np.ndarray]]:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    variants: list[tuple[str, np.ndarray]] = [("gray", gray)]
    if not try_harder:
        return variants

    variants.append(("adaptive", cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 5)))
    variants.append(("otsu", cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]))

    height, width = gray.shape[:2]
    if max(height, width) < 1600:
        scaled = cv2.resize(gray, (width * 2, height * 2), interpolation=cv2.INTER_CUBIC)
        variants.append(("upscale2x", scaled))

    sharpened = cv2.addWeighted(gray, 1.5, cv2.GaussianBlur(gray, (0, 0), 3), -0.5, 0)
    variants.append(("sharpen", sharpened))
    return variants


class CodeReaderService:
    """Единый сервис поиска и чтения QR/штрихкодов."""

    def decode_bgr(
        self,
        bgr: np.ndarray,
        *,
        kind_filter: str = "all",
        formats: Optional[list[str]] = None,
        try_harder: bool = False,
        use_opencv_qr_fallback: bool = True,
    ) -> DecodeResult:
        if bgr.ndim != 3 or bgr.shape[2] != 3:
            raise ValueError("input frame must be a BGR image with 3 channels")

        normalized_kind = kind_filter.strip().lower()
        if normalized_kind not in KIND_FILTERS:
            raise ValueError(f"kind_filter must be one of: {', '.join(sorted(KIND_FILTERS))}")

        zbar_symbols = _build_zbar_symbols(formats)
        if normalized_kind == "qr" and not zbar_symbols:
            zbar_symbols = [ZBarSymbol.QRCODE]

        collected: list[DecodedSymbol] = []
        passes_used = 0
        scan_dmtx = normalized_kind in {"all", "matrix"}
        for _, variant in _preprocess_variants(bgr, try_harder=try_harder):
            passes_used += 1
            collected.extend(_scan_pyzbar(variant, zbar_symbols))
            if scan_dmtx:
                collected.extend(_scan_dmtx(variant))

        if scan_dmtx and try_harder:
            gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
            quiet = max(8, min(gray.shape[:2]) // 10)
            collected.extend(
                _scan_dmtx(
                    cv2.copyMakeBorder(gray, quiet, quiet, quiet, quiet, cv2.BORDER_CONSTANT, value=255)
                )
            )

        if use_opencv_qr_fallback and normalized_kind in {"all", "qr"}:
            collected.extend(_scan_opencv_qr(bgr))

        filtered = _filter_by_kind(_dedupe_symbols(collected), normalized_kind)
        return DecodeResult(
            symbols=filtered,
            found=bool(filtered),
            passes_used=passes_used,
        )

    def decode_bytes(
        self,
        image_bytes: bytes,
        *,
        kind_filter: str = "all",
        formats: Optional[list[str]] = None,
        try_harder: bool = False,
        use_opencv_qr_fallback: bool = True,
    ) -> DecodeResult:
        array = np.frombuffer(image_bytes, dtype=np.uint8)
        bgr = cv2.imdecode(array, cv2.IMREAD_COLOR)
        if bgr is None:
            raise ValueError("failed to decode uploaded image bytes")
        return self.decode_bgr(
            bgr,
            kind_filter=kind_filter,
            formats=formats,
            try_harder=try_harder,
            use_opencv_qr_fallback=use_opencv_qr_fallback,
        )

    def _symbol_color(self, kind: str) -> tuple[int, int, int]:
        if kind == "qr":
            return (40, 220, 40)
        if kind == "matrix":
            return (220, 100, 255)
        if kind == "barcode":
            return (40, 160, 255)
        return (200, 200, 200)

    def _symbol_label(self, symbol: DecodedSymbol, index: int) -> str:
        payload = symbol.payload.replace("\n", " ").strip()
        if len(payload) > 32:
            payload = payload[:29] + "..."
        return f"{index}. {symbol.kind.upper()} {symbol.format}: {payload}"

    def draw_symbols(self, bgr: np.ndarray, symbols: Iterable[DecodedSymbol]) -> np.ndarray:
        output = bgr.copy()
        for index, symbol in enumerate(symbols, start=1):
            color = self._symbol_color(symbol.kind)
            if len(symbol.polygon) >= 2:
                points = np.array(symbol.polygon, dtype=np.int32).reshape((-1, 1, 2))
                cv2.polylines(output, [points], isClosed=True, color=color, thickness=3)
            rect = symbol.rect
            cv2.rectangle(
                output,
                (rect.x, rect.y),
                (rect.x + rect.width, rect.y + rect.height),
                color,
                2,
            )
            label = self._symbol_label(symbol, index)
            label_y = max(24, rect.y - 10)
            cv2.putText(
                output,
                label,
                (rect.x, label_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color,
                2,
                cv2.LINE_AA,
            )
        return output

    def build_annotated_preview(
        self,
        bgr: np.ndarray,
        symbols: Iterable[DecodedSymbol],
        *,
        preview_max_width: Optional[int] = None,
    ) -> np.ndarray:
        annotated = self.draw_symbols(bgr, symbols)
        if preview_max_width and preview_max_width > 0 and annotated.shape[1] > preview_max_width:
            height, width = annotated.shape[:2]
            target_height = max(1, round(height * preview_max_width / width))
            annotated = cv2.resize(
                annotated,
                (preview_max_width, target_height),
                interpolation=cv2.INTER_AREA,
            )
        return annotated

    @staticmethod
    def encode_preview_b64(
        image_bgr: np.ndarray,
        *,
        image_format: str = "jpeg",
        jpeg_quality: int = 85,
    ) -> tuple[str, str]:
        normalized = image_format.strip().lower()
        if normalized in {"jpg", "jpeg"}:
            ok, encoded = cv2.imencode(".jpg", image_bgr, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality])
            media_type = "image/jpeg"
        elif normalized == "png":
            ok, encoded = cv2.imencode(".png", image_bgr)
            media_type = "image/png"
        else:
            raise ValueError("image_format must be jpeg or png")
        if not ok:
            raise ValueError("failed to encode annotated preview")
        import base64

        return base64.b64encode(encoded.tobytes()).decode("ascii"), media_type
