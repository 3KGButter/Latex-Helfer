# LaTeX-Helfer

Web-Anwendung, die PDFs mit Mathe-Aufgaben in sauberen LaTeX-Code umwandelt –
inklusive Formeln, extrahierter Bilder und einer automatischen Überprüfung,
ob das aus dem Code neu erzeugte PDF dem Original entspricht.

## Funktionen

1. **PDF hochladen** – das Dokument wird in einem eigenen Projektordner
   abgelegt, alle eingebetteten Bilder/Grafiken werden automatisch in einen
   `images/`-Ordner extrahiert.
2. **Nach LaTeX konvertieren** – Claude (Modell `claude-opus-4-8`) transkribiert
   Text und vor allem die Formeln in korrektes LaTeX. Die extrahierten Bilder
   werden per `\includegraphics{images/...}` an der passenden Stelle
   eingebunden; Vektorgrafiken werden nach Möglichkeit mit TikZ nachgezeichnet.
3. **PDF erzeugen** – `latexmk`/`pdflatex` kompiliert den Code. Schlägt die
   Kompilierung fehl, korrigiert Claude die Fehler automatisch (bis zu
   3 Versuche).
4. **Überprüfen & korrigieren** – das erzeugte PDF wird Seite für Seite
   gerendert und mit dem Original verglichen. Gefundene Abweichungen
   (fehlender Text, falsche Formeln, fehlende Bilder) werden automatisch im
   LaTeX-Code korrigiert und neu kompiliert (bis zu 2 Runden). Am Ende gibt
   es einen Bericht.
5. **ZIP-Download** – `main.tex` + `images/` + `output.pdf` als Paket, sofort
   weiterverwendbar.

## Installation

Voraussetzungen: Python ≥ 3.10 und eine LaTeX-Distribution.

```bash
# Python-Abhängigkeiten
pip install -r requirements.txt

# LaTeX (Debian/Ubuntu)
sudo apt install texlive-latex-base texlive-latex-recommended \
    texlive-latex-extra texlive-fonts-recommended texlive-lang-german latexmk

# API-Schlüssel für die Konvertierung (https://platform.claude.com)
export ANTHROPIC_API_KEY="sk-ant-..."
```

## Starten

```bash
uvicorn latex_helfer.main:app --host 127.0.0.1 --port 8000
```

Dann <http://127.0.0.1:8000> im Browser öffnen.

## Ablauf in der Oberfläche

`Hochladen → Konvertieren → PDF erzeugen → Überprüfen → ZIP herunterladen`

Der LaTeX-Code lässt sich jederzeit im eingebauten Editor anpassen
(„Speichern“, dann erneut „PDF erzeugen“).

## Projektstruktur auf der Festplatte

```
projects/<projekt-id>/
├── original.pdf      hochgeladenes Original
├── images/           extrahierte Bilder (werden im Code referenziert)
├── main.tex          erzeugter LaTeX-Code
├── build/output.pdf  neu erzeugtes PDF
└── meta.json         Status + Prüfbericht
```

## Hinweise & Grenzen

- Die Konvertierung und die Überprüfung rufen die Claude API auf – je nach
  Dokumentlänge dauert ein Durchlauf einige Minuten und verursacht
  API-Kosten.
- Eingebettete **Rasterbilder** werden 1:1 extrahiert und eingebunden.
  **Vektorgrafiken** lassen sich nicht als Datei extrahieren; sie werden mit
  TikZ nachgebaut und können daher leicht vom Original abweichen.
- Der visuelle Vergleich umfasst die ersten 10 Seiten pro Runde; bei sehr
  langen Dokumenten den Rest stichprobenartig manuell prüfen.
- „Exakt wie das Original“ heißt: gleicher Inhalt, gleiche Formeln, gleiche
  Struktur. Zeilenumbrüche und Schriftbild können minimal abweichen, weil
  das Original meist mit anderer Software gesetzt wurde.
