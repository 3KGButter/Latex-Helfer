"""Projektverwaltung: jedes hochgeladene PDF bekommt einen eigenen Ordner.

Struktur eines Projekts:
    projects/<id>/
        original.pdf        hochgeladene Datei
        images/             aus dem PDF extrahierte Bilder/Grafiken
        main.tex            erzeugter LaTeX-Code
        build/              Kompilier-Ausgabe (output.pdf, Logs)
        meta.json           Status und Metadaten
"""

from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path

PROJECTS_DIR = Path(__file__).resolve().parent.parent / "projects"


def _slugify(name: str) -> str:
    base = re.sub(r"\.pdf$", "", name, flags=re.IGNORECASE)
    base = re.sub(r"[^A-Za-z0-9_-]+", "-", base).strip("-").lower()
    return base[:40] or "dokument"


def create_project(filename: str, pdf_bytes: bytes) -> str:
    project_id = f"{_slugify(filename)}-{uuid.uuid4().hex[:6]}"
    root = PROJECTS_DIR / project_id
    (root / "images").mkdir(parents=True)
    (root / "build").mkdir()
    (root / "original.pdf").write_bytes(pdf_bytes)
    save_meta(project_id, {
        "id": project_id,
        "filename": filename,
        "created": time.time(),
        "status": "hochgeladen",
        "images": [],
        "verify_report": None,
    })
    return project_id


def project_root(project_id: str) -> Path:
    # Schutz gegen Pfad-Manipulation
    if not re.fullmatch(r"[A-Za-z0-9_-]+", project_id):
        raise ValueError("Ungültige Projekt-ID")
    root = PROJECTS_DIR / project_id
    if not root.is_dir():
        raise FileNotFoundError(f"Projekt {project_id} existiert nicht")
    return root


def load_meta(project_id: str) -> dict:
    return json.loads((project_root(project_id) / "meta.json").read_text())


def save_meta(project_id: str, meta: dict) -> None:
    path = PROJECTS_DIR / project_id / "meta.json"
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2))


def update_meta(project_id: str, **fields) -> dict:
    meta = load_meta(project_id)
    meta.update(fields)
    save_meta(project_id, meta)
    return meta


def list_projects() -> list[dict]:
    if not PROJECTS_DIR.is_dir():
        return []
    metas = []
    for d in PROJECTS_DIR.iterdir():
        meta_file = d / "meta.json"
        if meta_file.is_file():
            try:
                metas.append(json.loads(meta_file.read_text()))
            except json.JSONDecodeError:
                continue
    return sorted(metas, key=lambda m: m.get("created", 0), reverse=True)


def read_tex(project_id: str) -> str | None:
    tex = project_root(project_id) / "main.tex"
    return tex.read_text() if tex.is_file() else None


def write_tex(project_id: str, content: str) -> None:
    (project_root(project_id) / "main.tex").write_text(content)
