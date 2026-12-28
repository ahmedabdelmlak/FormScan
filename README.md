# FormScan

FormScan is a Windows desktop app that reads scanned invoices and filled-in forms (photos, scans, PDF) and turns them into structured data. Everything runs on the user's own PC, without Internet: documents never leave the computer.

## What it does

- Finds the printed labels, values, article tables, totals and VAT lines of a document.
- Shows the first document for review, then reads the others of the same kind the same way. Layouts are saved and recognised next time.
- Highlights doubtful values in yellow and flags stamps, so the user can check and correct them.
- Sets empty or unrelated pages aside and handles multi-page documents.
- Exports to Excel, Word or PDF.
- Includes a free trial and signed licences tied to one PC.

The interface is in French. Two editions use the same code with a different model: **F** (French, light PCs) and **A** (Arabic and other documents, more memory).

## Tech stack

- **Language:** Python 3.12
- **Interface:** PySide6 (Qt 6)
- **AI engine:** llama.cpp (`llama-server`, on `127.0.0.1` only) with GGUF vision models: LFM3-VL 2B (F) and Qwen3.5 4B (A)
- **Image and PDF:** OpenCV, NumPy, Pillow, Qt PDF, pypdf
- **Export:** openpyxl, python-docx
- **Licences:** Ed25519 signatures (`cryptography`)
- **Packaging:** PyInstaller and a small C# launcher that makes a single portable exe

## Main files

| Path | Role |
|---|---|
| `auto_app.py` | Main window and entry point |
| `factures_app.py` | Shared screens, review and export |
| `auto_layout.py`, `invoice.py` | Layout discovery and reading |
| `engine.py`, `hardware.py`, `optimise.py` | AI engine, PC checks and speed tuning |
| `export.py`, `license.py` | Export and licence checks |
| `tools/` | Build scripts and tests |
| `demo/` | Generators for fictional test documents |

Run from source with `python auto_app.py`.

## Not in this repository

The AI models, llama.cpp binaries, builds, licence-issuing tools and internal notes are left out. The app needs `models/` and `llama/` (or `llama_gpu/`) added locally to read documents, and some tests need files that are not published.

## Rights

No open-source licence is granted. All rights reserved.
