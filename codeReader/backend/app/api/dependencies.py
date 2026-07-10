import os
from concurrent.futures import ThreadPoolExecutor

from app.services.code_reader_service import CodeReaderService


def _decode_worker_count() -> int:
    raw = os.environ.get("CODE_READER_WORKERS", "8").strip()
    try:
        return max(1, min(32, int(raw)))
    except ValueError:
        return 8


code_reader_service = CodeReaderService()
decode_executor = ThreadPoolExecutor(max_workers=_decode_worker_count(), thread_name_prefix="decode")
