ZBar native libraries for Windows 64-bit (used by pyzbar).

Files:
  libzbar-64.dll  — barcode/QR decoder
  libiconv.dll    — dependency required by libzbar on Windows

After `pip install -r requirements.txt`, run from repo root:
  powershell -ExecutionPolicy Bypass -File scripts/setup_native.ps1

Or:
  python scripts/setup_native.py

These DLLs are vendored for offline deployment across test machines.
