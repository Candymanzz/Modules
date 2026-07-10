from app.api.schemas import DecodeResponse, DecodedSymbolResponse, SymbolRectResponse
from app.services.code_reader_models import DecodeResult


def to_decode_response(result: DecodeResult, detector_id: str) -> DecodeResponse:
    symbols = [
        DecodedSymbolResponse(
            payload=symbol.payload,
            format=symbol.format,
            kind=symbol.kind,
            rect=SymbolRectResponse(
                x=symbol.rect.x,
                y=symbol.rect.y,
                width=symbol.rect.width,
                height=symbol.rect.height,
            ),
            polygon=list(symbol.polygon),
            orientation=symbol.orientation,
        )
        for symbol in result.symbols
    ]
    return DecodeResponse(
        found=result.found,
        count=len(symbols),
        symbols=symbols,
        passes_used=result.passes_used,
        detector_id=detector_id,
    )
