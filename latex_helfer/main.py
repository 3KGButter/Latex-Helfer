"""FastAPI-Anwendung: Upload, Konvertierung, Kompilierung, Überprüfung."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel

from . import converter, pdf_utils, storage
from .verifier import compile_with_fixes, verify_project

app = FastAPI(title="LaTeX-Helfer")

INDEX_HTML = (Path(__file__).parent / "index.html").read_text()


class TexBody(BaseModel):
    tex: str


def _meta_or_404(project_id: str) -> dict:
    try:
        return storage.load_meta(project_id)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Projekt nicht gefunden")


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX_HTML


@app.get("/api/projects")
def list_projects() -> list[dict]:
    return storage.list_projects()


@app.post("/api/projects")
async def upload(file: UploadFile) -> dict:
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Bitte eine PDF-Datei hochladen.")
    data = await file.read()
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "Die Datei ist kein gültiges PDF.")

    project_id = storage.create_project(file.filename, data)
    root = storage.project_root(project_id)
    images = pdf_utils.extract_images(root / "original.pdf", root / "images")
    meta = storage.update_meta(
        project_id,
        images=images,
        pages=pdf_utils.page_count(root / "original.pdf"),
        status="hochgeladen",
    )
    return meta


@app.get("/api/projects/{project_id}")
def get_project(project_id: str) -> dict:
    meta = _meta_or_404(project_id)
    meta["tex"] = storage.read_tex(project_id)
    meta["has_output"] = (storage.project_root(project_id) / "build" / "output.pdf").is_file()
    return meta


@app.post("/api/projects/{project_id}/convert")
def convert(project_id: str) -> dict:
    meta = _meta_or_404(project_id)
    root = storage.project_root(project_id)
    storage.update_meta(project_id, status="konvertiert …")
    try:
        tex = converter.convert_pdf_to_latex(root / "original.pdf", meta["images"])
    except Exception as exc:
        storage.update_meta(project_id, status="Fehler bei Konvertierung")
        raise HTTPException(502, f"Konvertierung fehlgeschlagen: {exc}")
    storage.write_tex(project_id, tex)
    storage.update_meta(project_id, status="konvertiert")
    return {"tex": tex}


@app.put("/api/projects/{project_id}/tex")
def save_tex(project_id: str, body: TexBody) -> dict:
    _meta_or_404(project_id)
    storage.write_tex(project_id, body.tex)
    return {"ok": True}


@app.post("/api/projects/{project_id}/compile")
def compile_endpoint(project_id: str) -> dict:
    _meta_or_404(project_id)
    root = storage.project_root(project_id)
    log_lines: list[str] = []
    result = compile_with_fixes(root, log_lines)
    storage.update_meta(
        project_id, status="kompiliert" if result.success else "Kompilierfehler"
    )
    return {
        "success": result.success,
        "log": result.log,
        "fix_log": log_lines,
        "tex": storage.read_tex(project_id),
    }


@app.post("/api/projects/{project_id}/verify")
def verify(project_id: str) -> dict:
    _meta_or_404(project_id)
    report = verify_project(project_id)
    storage.update_meta(
        project_id,
        status={"ok": "verifiziert ✓", "abweichungen": "Abweichungen"}.get(
            report["status"], "Fehler bei Prüfung"
        ),
        verify_report=report,
    )
    report["tex"] = storage.read_tex(project_id)
    return report


@app.get("/api/projects/{project_id}/file/{name}")
def get_file(project_id: str, name: str) -> FileResponse:
    root = storage.project_root(project_id)
    allowed = {
        "original.pdf": root / "original.pdf",
        "output.pdf": root / "build" / "output.pdf",
        "main.tex": root / "main.tex",
    }
    path = allowed.get(name)
    if path is None or not path.is_file():
        raise HTTPException(404, "Datei nicht gefunden")
    media = "application/pdf" if name.endswith(".pdf") else "text/plain"
    return FileResponse(path, media_type=media)


@app.get("/api/projects/{project_id}/images/{name}")
def get_image(project_id: str, name: str) -> FileResponse:
    root = storage.project_root(project_id)
    path = (root / "images" / name).resolve()
    if not path.is_file() or path.parent != (root / "images").resolve():
        raise HTTPException(404, "Bild nicht gefunden")
    return FileResponse(path, media_type="image/png")


@app.get("/api/projects/{project_id}/download")
def download_zip(project_id: str) -> Response:
    """ZIP mit main.tex, allen Bildern und (falls vorhanden) output.pdf."""
    _meta_or_404(project_id)
    root = storage.project_root(project_id)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        tex = root / "main.tex"
        if tex.is_file():
            zf.write(tex, "main.tex")
        for img in sorted((root / "images").glob("*")):
            zf.write(img, f"images/{img.name}")
        output = root / "build" / "output.pdf"
        if output.is_file():
            zf.write(output, "output.pdf")
    buf.seek(0)
    return Response(
        buf.read(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{project_id}.zip"'
        },
    )
