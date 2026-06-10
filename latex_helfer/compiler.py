"""Kompiliert main.tex zu build/output.pdf (latexmk, Fallback pdflatex)."""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

TIMEOUT = 180


@dataclass
class CompileResult:
    success: bool
    log: str
    pdf_path: Path | None


def latex_available() -> bool:
    return shutil.which("latexmk") is not None or shutil.which("pdflatex") is not None


def _error_excerpt(log: str, max_chars: int = 6000) -> str:
    """Zieht die relevanten Fehlerzeilen aus einem LaTeX-Log."""
    lines = log.splitlines()
    picked: list[str] = []
    for i, line in enumerate(lines):
        if line.startswith("!") or "Error" in line or "Emergency stop" in line:
            picked.extend(lines[i:i + 6])
            picked.append("...")
    excerpt = "\n".join(picked) if picked else log[-max_chars:]
    return excerpt[:max_chars]


def compile_project(root: Path) -> CompileResult:
    """Kompiliert <root>/main.tex nach <root>/build/output.pdf."""
    tex = root / "main.tex"
    build = root / "build"
    build.mkdir(exist_ok=True)
    if not tex.is_file():
        return CompileResult(False, "main.tex existiert nicht.", None)
    if not latex_available():
        return CompileResult(
            False,
            "Kein LaTeX-Compiler gefunden. Bitte TeX Live installieren "
            "(z. B. apt install texlive-latex-extra latexmk).",
            None,
        )

    if shutil.which("latexmk"):
        cmd = [
            "latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error",
            "-output-directory=build", "main.tex",
        ]
        runs = 1
    else:
        cmd = [
            "pdflatex", "-interaction=nonstopmode", "-halt-on-error",
            "-output-directory=build", "main.tex",
        ]
        runs = 2  # zweimal für Referenzen

    log = ""
    try:
        for _ in range(runs):
            proc = subprocess.run(
                cmd, cwd=root, capture_output=True, text=True, timeout=TIMEOUT,
            )
            log = proc.stdout + "\n" + proc.stderr
            if proc.returncode != 0:
                break
        success = proc.returncode == 0
    except subprocess.TimeoutExpired:
        return CompileResult(False, "Kompilierung abgebrochen (Timeout).", None)

    pdf = build / "main.pdf"
    output = build / "output.pdf"
    if success and pdf.is_file():
        shutil.copyfile(pdf, output)
        return CompileResult(True, _tail(log), output)
    return CompileResult(False, _error_excerpt(log), None)


def _tail(log: str, max_chars: int = 3000) -> str:
    return log[-max_chars:]
