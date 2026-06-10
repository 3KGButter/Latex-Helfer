"""PDF-Hilfsfunktionen: Bilder extrahieren und Seiten als PNG rendern."""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF

# Sehr kleine Bilder (Linien, Bullet-Punkte, Scan-Artefakte) überspringen
MIN_DIMENSION = 24


def extract_images(pdf_path: Path, images_dir: Path) -> list[dict]:
    """Extrahiert alle eingebetteten Rasterbilder eines PDFs.

    Liefert eine Liste mit Dateiname, Seite und Pixelmaßen, damit der
    Konverter die Bilder im LaTeX-Code referenzieren kann.
    """
    images_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []
    seen_xrefs: set[int] = set()

    with fitz.open(pdf_path) as doc:
        for page_index, page in enumerate(doc, start=1):
            counter = 0
            for img in page.get_images(full=True):
                xref = img[0]
                if xref in seen_xrefs:
                    continue
                seen_xrefs.add(xref)

                try:
                    pix = fitz.Pixmap(doc, xref)
                    if pix.width < MIN_DIMENSION or pix.height < MIN_DIMENSION:
                        continue
                    # CMYK oder andere Farbräume nach RGB wandeln
                    if pix.colorspace and pix.colorspace.n > 3:
                        pix = fitz.Pixmap(fitz.csRGB, pix)
                    # Transparenzmaske anwenden, falls vorhanden
                    smask = img[1]
                    if smask > 0:
                        mask = fitz.Pixmap(doc, smask)
                        try:
                            pix = fitz.Pixmap(pix, mask)
                        except Exception:
                            pass
                    counter += 1
                    name = f"bild-s{page_index:02d}-{counter:02d}.png"
                    pix.save(images_dir / name)
                    results.append({
                        "name": name,
                        "page": page_index,
                        "width": pix.width,
                        "height": pix.height,
                    })
                except Exception:
                    # Einzelne defekte Bilder dürfen den Import nicht stoppen
                    continue
    return results


def page_count(pdf_path: Path) -> int:
    with fitz.open(pdf_path) as doc:
        return doc.page_count


def render_pages(pdf_path: Path, dpi: int = 110, max_pages: int = 20) -> list[bytes]:
    """Rendert PDF-Seiten als PNG-Bytes (für den visuellen Vergleich)."""
    pages: list[bytes] = []
    with fitz.open(pdf_path) as doc:
        for page in doc:
            if len(pages) >= max_pages:
                break
            pages.append(page.get_pixmap(dpi=dpi).tobytes("png"))
    return pages
