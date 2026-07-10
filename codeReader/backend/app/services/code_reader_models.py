from dataclasses import dataclass, field
from typing import Literal, Optional


CodeKind = Literal["qr", "barcode", "matrix", "unknown"]


@dataclass(frozen=True)
class SymbolRect:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class DecodedSymbol:
    payload: str
    format: str
    kind: CodeKind
    rect: SymbolRect
    polygon: tuple[tuple[int, int], ...] = field(default_factory=tuple)
    orientation: Optional[int | str] = None


@dataclass(frozen=True)
class DecodeResult:
    symbols: tuple[DecodedSymbol, ...]
    found: bool
    passes_used: int
