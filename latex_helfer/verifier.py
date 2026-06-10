"""Überprüfung: kompiliert das Dokument, vergleicht das Ergebnis visuell mit
dem Original und lässt Claude Abweichungen korrigieren."""

from __future__ import annotations

import base64
import json
from pathlib import Path

from . import converter, pdf_utils, storage
from .compiler import compile_project

MAX_FIX_ATTEMPTS = 3      # Korrekturversuche bei Kompilierfehlern
MAX_COMPARE_ROUNDS = 2    # visuelle Vergleichs-/Korrekturrunden
MAX_COMPARE_PAGES = 10    # Seiten, die pro Runde verglichen werden

COMPARE_SYSTEM_PROMPT = """\
Du bist ein akribischer Korrektor. Du erhältst Seiten eines Original-PDFs und
die entsprechenden Seiten eines aus LaTeX neu erzeugten PDFs sowie den
LaTeX-Quelltext. Prüfe, ob das neue Dokument inhaltlich exakt mit dem
Original übereinstimmt. Entscheidend sind:
- Vollständigkeit des Textes (nichts fehlt, nichts erfunden)
- Korrektheit ALLER Formeln (Symbole, Indizes, Exponenten, Brüche, Vorzeichen)
- Vorhandensein und Position aller Bilder/Grafiken
- Struktur (Nummerierung, Reihenfolge, Tabellen)
Kleinere Unterschiede in Zeilenumbrüchen, Schriftart oder exakter
Positionierung sind akzeptabel.

Wenn du Abweichungen findest, liefere den vollständigen korrigierten
LaTeX-Quelltext in corrected_latex. Wenn alles übereinstimmt, setze
status auf "ok" und corrected_latex auf null.
"""

COMPARE_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["ok", "abweichungen"]},
        "issues": {
            "type": "array",
            "items": {"type": "string"},
        },
        "corrected_latex": {"anyOf": [{"type": "string"}, {"type": "null"}]},
    },
    "required": ["status", "issues", "corrected_latex"],
    "additionalProperties": False,
}


def compile_with_fixes(root: Path, log_lines: list[str]):
    """Kompiliert und lässt Claude Fehler beheben (bis MAX_FIX_ATTEMPTS)."""
    result = compile_project(root)
    attempt = 0
    while not result.success and attempt < MAX_FIX_ATTEMPTS:
        attempt += 1
        log_lines.append(
            f"Kompilierfehler – Korrekturversuch {attempt}/{MAX_FIX_ATTEMPTS} …"
        )
        tex = (root / "main.tex").read_text()
        try:
            fixed = converter.fix_latex(tex, result.log)
        except Exception as exc:
            log_lines.append(f"Automatische Korrektur nicht möglich: {exc}")
            break
        (root / "main.tex").write_text(fixed)
        result = compile_project(root)
    return result


def _compare_pages(original: Path, generated: Path, tex: str) -> dict:
    """Lässt Claude die gerenderten Seiten beider PDFs vergleichen."""
    orig_pages = pdf_utils.render_pages(original, max_pages=MAX_COMPARE_PAGES)
    gen_pages = pdf_utils.render_pages(generated, max_pages=MAX_COMPARE_PAGES)

    content: list[dict] = [{
        "type": "text",
        "text": (
            f"Original hat {pdf_utils.page_count(original)} Seiten, das neu "
            f"erzeugte PDF {pdf_utils.page_count(generated)} Seiten. "
            f"Verglichen werden die ersten {max(len(orig_pages), len(gen_pages))} Seiten."
        ),
    }]
    for i in range(max(len(orig_pages), len(gen_pages))):
        if i < len(orig_pages):
            content.append({"type": "text", "text": f"Seite {i + 1} – ORIGINAL:"})
            content.append(_image_block(orig_pages[i]))
        if i < len(gen_pages):
            content.append({"type": "text", "text": f"Seite {i + 1} – NEU ERZEUGT:"})
            content.append(_image_block(gen_pages[i]))
    content.append({
        "type": "text",
        "text": "=== LATEX-QUELLTEXT ===\n" + tex,
    })

    client = converter._client()
    with client.messages.stream(
        model=converter.MODEL,
        max_tokens=64000,
        thinking={"type": "adaptive"},
        system=COMPARE_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
        output_config={"format": {"type": "json_schema", "schema": COMPARE_SCHEMA}},
    ) as stream:
        message = stream.get_final_message()

    text = next(b.text for b in message.content if b.type == "text")
    return json.loads(text)


def _image_block(png_bytes: bytes) -> dict:
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": "image/png",
            "data": base64.standard_b64encode(png_bytes).decode(),
        },
    }


def verify_project(project_id: str) -> dict:
    """Komplette Überprüfung eines Projekts. Liefert einen Bericht."""
    root = storage.project_root(project_id)
    original = root / "original.pdf"
    log_lines: list[str] = []
    report: dict = {"rounds": [], "log": log_lines}

    # Schritt 1: Kompilieren (mit automatischer Fehlerkorrektur)
    log_lines.append("Kompiliere Dokument …")
    result = compile_with_fixes(root, log_lines)
    if not result.success:
        report["status"] = "fehler"
        report["message"] = "Dokument kompiliert auch nach Korrekturen nicht."
        report["compile_log"] = result.log
        return report
    log_lines.append("Kompilierung erfolgreich.")

    # Schritt 2: visuelle Vergleichs- und Korrekturrunden
    for round_no in range(1, MAX_COMPARE_ROUNDS + 1):
        log_lines.append(f"Visueller Vergleich, Runde {round_no} …")
        tex = (root / "main.tex").read_text()
        verdict = _compare_pages(original, result.pdf_path, tex)
        report["rounds"].append({
            "round": round_no,
            "status": verdict["status"],
            "issues": verdict["issues"],
        })

        if verdict["status"] == "ok":
            report["status"] = "ok"
            report["message"] = "Das erzeugte PDF stimmt mit dem Original überein."
            return report

        log_lines.append(
            f"{len(verdict['issues'])} Abweichung(en) gefunden – korrigiere …"
        )
        if not verdict.get("corrected_latex"):
            break
        (root / "main.tex").write_text(verdict["corrected_latex"])
        result = compile_with_fixes(root, log_lines)
        if not result.success:
            report["status"] = "fehler"
            report["message"] = "Korrigierte Version kompiliert nicht."
            report["compile_log"] = result.log
            return report

    report["status"] = "abweichungen"
    report["message"] = (
        "Es verbleiben Abweichungen – bitte die gelisteten Punkte manuell prüfen."
    )
    return report
