"""PDF → LaTeX-Konvertierung über die Claude API."""

from __future__ import annotations

import base64
import re
from pathlib import Path

import anthropic

MODEL = "claude-opus-4-8"

SYSTEM_PROMPT = """\
Du bist ein Experte für die Transkription mathematischer Dokumente nach LaTeX.
Du erhältst ein PDF (z. B. Mathe-Aufgabenblätter) und erzeugst daraus ein
vollständiges, eigenständig kompilierbares LaTeX-Dokument.

Regeln:
- Transkribiere den GESAMTEN Text originalgetreu, inklusive Nummerierungen,
  Überschriften, Aufgabenstellungen und Punktangaben.
- Setze ALLE Formeln in korrektes LaTeX (inline $...$, abgesetzt \\[...\\] oder
  passende Umgebungen wie align). Achte penibel auf Indizes, Exponenten,
  Brüche, Wurzeln, Vektoren, Matrizen und Sonderzeichen.
- Bilde das Layout des Originals so genau wie möglich nach (Reihenfolge,
  Absätze, Listen, Tabellen, Seitenumbrüche mit \\newpage wo nötig).
- Verwende dokumentklasse article (oder passender), Pakete: inputenc/fontenc
  bzw. unicode-fähig, amsmath, amssymb, graphicx, geometry; bei deutschem
  Text zusätzlich \\usepackage[ngerman]{babel}.
- Extrahierte Bilder liegen im Unterordner images/. Binde jedes Bild an der
  inhaltlich passenden Stelle mit \\includegraphics ein, z. B.
  \\includegraphics[width=0.6\\textwidth]{images/bild-s01-01.png}.
  Wähle die Breite anhand der Größe im Original.
- Diagramme oder Zeichnungen, zu denen KEIN extrahiertes Bild existiert
  (Vektorgrafiken), zeichnest du nach Möglichkeit mit TikZ/pgfplots nach
  (\\usepackage{tikz} bzw. pgfplots dann einbinden).
- Erfinde nichts hinzu und lasse nichts weg.
- Antworte AUSSCHLIESSLICH mit dem LaTeX-Quelltext, ohne Markdown-Zaun und
  ohne Erklärungen davor oder danach.
"""

FIX_SYSTEM_PROMPT = """\
Du bist ein LaTeX-Experte. Du erhältst ein LaTeX-Dokument, das nicht
kompiliert, zusammen mit dem Fehlerprotokoll. Korrigiere die Fehler mit
minimalen Änderungen am Inhalt. Antworte AUSSCHLIESSLICH mit dem
vollständigen korrigierten LaTeX-Quelltext, ohne Markdown-Zaun und ohne
Erklärungen.
"""


def _client() -> anthropic.Anthropic:
    # Liest ANTHROPIC_API_KEY aus der Umgebung
    return anthropic.Anthropic()


def _strip_fences(text: str) -> str:
    text = text.strip()
    match = re.match(r"^```(?:latex|tex)?\s*\n(.*)\n```\s*$", text, re.DOTALL)
    return match.group(1) if match else text


def _image_inventory(images: list[dict]) -> str:
    if not images:
        return "Es wurden keine eingebetteten Bilder extrahiert."
    lines = ["Folgende Bilder wurden aus dem PDF extrahiert (Pfad relativ zum Dokument):"]
    for img in images:
        lines.append(
            f"- images/{img['name']} (Seite {img['page']}, "
            f"{img['width']}x{img['height']} px)"
        )
    return "\n".join(lines)


def convert_pdf_to_latex(pdf_path: Path, images: list[dict]) -> str:
    """Schickt das PDF an Claude und liefert den LaTeX-Quelltext zurück."""
    pdf_b64 = base64.standard_b64encode(pdf_path.read_bytes()).decode()

    user_content = [
        {
            "type": "document",
            "source": {
                "type": "base64",
                "media_type": "application/pdf",
                "data": pdf_b64,
            },
        },
        {
            "type": "text",
            "text": (
                "Wandle dieses PDF in ein vollständiges LaTeX-Dokument um.\n\n"
                + _image_inventory(images)
            ),
        },
    ]

    with _client().messages.stream(
        model=MODEL,
        max_tokens=64000,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
    ) as stream:
        message = stream.get_final_message()

    text = "".join(b.text for b in message.content if b.type == "text")
    return _strip_fences(text)


def fix_latex(tex: str, error_log: str) -> str:
    """Lässt Claude Kompilierfehler im LaTeX-Code beheben."""
    prompt = (
        "Das folgende LaTeX-Dokument kompiliert nicht.\n\n"
        "=== FEHLERPROTOKOLL (Auszug) ===\n"
        f"{error_log}\n\n"
        "=== DOKUMENT ===\n"
        f"{tex}"
    )
    with _client().messages.stream(
        model=MODEL,
        max_tokens=64000,
        thinking={"type": "adaptive"},
        system=FIX_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        message = stream.get_final_message()

    text = "".join(b.text for b in message.content if b.type == "text")
    return _strip_fences(text)
