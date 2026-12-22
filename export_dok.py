"""Artefakte als echtes Dokument exportieren: PDF (über Edge/Chrome), Word (.docx) und Markdown.

Nova baut Dokumente intern als Webseite (html/index.html). Für den Nutzer zählt aber eine Datei, die er
öffnen, weitergeben und drucken kann – nicht der Arbeitsordner als ZIP.
"""
import html as htmlmod
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from html.parser import HTMLParser
from pathlib import Path

UEBERSPRINGEN = {"script", "style", "head", "title", "nav", "button", "svg", "noscript", "template", "form", "select"}
BLOCK = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "pre", "blockquote", "td", "th", "figcaption", "dt", "dd"}


class _Leser(HTMLParser):
    """Zerlegt die Seite in Blöcke: (art, ebene, teile) – teile = [(text, fett, kursiv, code)]."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.bloecke, self.aktuell, self.art = [], [], None
        self.weg = 0            # Tiefe in übersprungenen Elementen
        self.fett = self.kursiv = self.code = 0
        self.listen = []        # Stapel: "ul" / "ol" mit Zähler
        self.zeile, self.in_tabelle = None, 0

    def _schliessen(self):
        if self.art and any(t.strip() for t, *_ in self.aktuell):
            self.bloecke.append((self.art, len(self.listen), self.aktuell))
        self.aktuell, self.art = [], None

    def handle_starttag(self, tag, attrs):
        if tag in UEBERSPRINGEN or (dict(attrs).get("aria-hidden") == "true" and tag != "span"):
            self.weg += 1
            return
        if self.weg:
            return
        if tag in ("ul", "ol"):
            self._schliessen()
            self.listen.append([tag, 0])
        elif tag == "table":
            self._schliessen()
            self.in_tabelle += 1
        elif tag == "tr":
            self._schliessen()
            self.zeile = []
        elif tag in ("td", "th"):
            self._schliessen()
            self.art = tag
        elif tag in BLOCK:
            self._schliessen()
            self.art = tag
            if tag == "li" and self.listen:
                self.listen[-1][1] += 1
                nr = self.listen[-1][1]
                self.art = f"li:{self.listen[-1][0]}:{nr}"
        elif tag in ("b", "strong"):
            self.fett += 1
        elif tag in ("i", "em"):
            self.kursiv += 1
        elif tag == "code":
            self.code += 1
        elif tag == "br":
            self.aktuell.append(("\n", 0, 0, 0))
        elif tag in ("div", "section", "article", "header", "footer", "main", "aside") and self.art not in (None,) \
                and not self.art.startswith(("li", "td", "th")):
            self._schliessen()

    def handle_endtag(self, tag):
        if tag in UEBERSPRINGEN:
            self.weg = max(0, self.weg - 1)
            return
        if self.weg:
            return
        if tag in ("ul", "ol"):
            self._schliessen()
            if self.listen:
                self.listen.pop()
        elif tag in ("td", "th"):
            if self.zeile is not None:
                text = "".join(t for t, *_ in self.aktuell).strip()
                self.zeile.append((text, tag == "th"))
            self.aktuell, self.art = [], None
        elif tag == "tr":
            if self.zeile:
                self.bloecke.append(("tr", 0, self.zeile))
            self.zeile = None
        elif tag == "table":
            self.in_tabelle = max(0, self.in_tabelle - 1)
        elif tag in BLOCK or tag.startswith("h"):
            self._schliessen()
        elif tag in ("b", "strong"):
            self.fett = max(0, self.fett - 1)
        elif tag in ("i", "em"):
            self.kursiv = max(0, self.kursiv - 1)
        elif tag == "code":
            self.code = max(0, self.code - 1)

    def handle_data(self, data):
        if self.weg:
            return
        if self.art is None:
            if not data.strip():
                return
            self.art = "p"      # loser Text in einem <div>
        if self.art != "pre":
            data = re.sub(r"\s+", " ", data)
        self.aktuell.append((data, self.fett > 0, self.kursiv > 0, self.code > 0))

    def ergebnis(self):
        self._schliessen()
        return self.bloecke


def bloecke(html_text):
    p = _Leser()
    p.feed(html_text or "")
    out = []
    for art, ebene, teile in p.ergebnis():
        if art != "tr":
            # Leerraum am Anfang/Ende des Blocks entfernen
            while teile and not teile[0][0].strip():
                teile = teile[1:]
            while teile and not teile[-1][0].strip():
                teile = teile[:-1]
            if teile:
                teile = [(teile[0][0].lstrip(),) + tuple(teile[0][1:])] + teile[1:]
                teile = teile[:-1] + [(teile[-1][0].rstrip(),) + tuple(teile[-1][1:])]
        out.append((art, ebene, teile))
    return out


def titel(html_text):
    m = re.search(r"<title[^>]*>(.*?)</title>", html_text or "", re.S | re.I)
    return htmlmod.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""


# ------------------------------------------------------------------ Markdown
def als_markdown(html_text):
    zeilen, tabelle = [], []

    def inline(teile):
        s = ""
        for t, f, k, c in teile:
            if not t.strip() or t == "\n":
                s += t if t != "\n" else "  \n"
                continue
            vor, kern, nach = re.match(r"(\s*)(.*?)(\s*)$", t, re.S).groups()
            if c:
                kern = f"`{kern}`"
            elif f and k:
                kern = f"***{kern}***"
            elif f:
                kern = f"**{kern}**"
            elif k:
                kern = f"*{kern}*"
            s += vor + kern + nach
        return s.strip()

    def tabelle_raus():
        if not tabelle:
            return
        breite = max(len(z) for z in tabelle)
        rows = [[c for c, _ in z] + [""] * (breite - len(z)) for z in tabelle]
        zeilen.append("| " + " | ".join(rows[0]) + " |")
        zeilen.append("|" + "---|" * breite)
        for r in rows[1:]:
            zeilen.append("| " + " | ".join(r) + " |")
        zeilen.append("")
        tabelle.clear()

    for art, ebene, teile in bloecke(html_text):
        if art == "tr":
            tabelle.append(teile)
            continue
        tabelle_raus()
        if art.startswith("h") and len(art) == 2:
            zeilen += ["#" * int(art[1]) + " " + inline(teile), ""]
        elif art.startswith("li:"):
            _, typ, nr = art.split(":")
            zeichen = f"{nr}." if typ == "ol" else "-"
            zeilen.append("  " * max(0, ebene - 1) + f"{zeichen} {inline(teile)}")
        elif art == "pre":
            zeilen += ["```", "".join(t for t, *_ in teile).rstrip(), "```", ""]
        elif art == "blockquote":
            zeilen += ["> " + inline(teile), ""]
        else:
            if zeilen and re.match(r"\s*(-|\d+\.) ", zeilen[-1] or ""):
                zeilen.append("")
            zeilen += [inline(teile), ""]
    tabelle_raus()
    text = "\n".join(zeilen)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


# ------------------------------------------------------------------ Word (.docx, ohne Zusatzpaket)
def _x(s):
    return htmlmod.escape(s, quote=False)


def _lauf(t, f=False, k=False, c=False):
    eig = ("<w:b/>" if f else "") + ("<w:i/>" if k else "") + \
          ('<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/>' if c else "")
    teile = t.split("\n")
    xml = ""
    for i, stueck in enumerate(teile):
        if i:
            xml += "<w:r><w:br/></w:r>"
        if stueck:
            xml += f'<w:r>{"<w:rPr>" + eig + "</w:rPr>" if eig else ""}<w:t xml:space="preserve">{_x(stueck)}</w:t></w:r>'
    return xml


def _absatz(teile, stil=None, einzug=0):
    ppr = ""
    if stil or einzug:
        ppr = "<w:pPr>" + (f'<w:pStyle w:val="{stil}"/>' if stil else "") + \
              (f'<w:ind w:left="{einzug}" w:hanging="300"/>' if einzug else "") + "</w:pPr>"
    return f"<w:p>{ppr}{''.join(_lauf(*t) for t in teile)}</w:p>"


STILE = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/><w:lang w:val="de-DE"/></w:rPr></w:rPrDefault>
<w:pPrDefault><w:pPr><w:spacing w:after="160" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Standard"><w:name w:val="Normal"/></w:style>
<w:style w:type="paragraph" w:styleId="Titel"><w:name w:val="Title"/><w:basedOn w:val="Standard"/><w:pPr><w:spacing w:after="240"/></w:pPr><w:rPr><w:b/><w:sz w:val="44"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="berschrift1"><w:name w:val="heading 1"/><w:basedOn w:val="Standard"/><w:pPr><w:keepNext/><w:spacing w:before="360" w:after="120"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:sz w:val="36"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="berschrift2"><w:name w:val="heading 2"/><w:basedOn w:val="Standard"/><w:pPr><w:keepNext/><w:spacing w:before="280" w:after="100"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:sz w:val="30"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="berschrift3"><w:name w:val="heading 3"/><w:basedOn w:val="Standard"/><w:pPr><w:keepNext/><w:spacing w:before="220" w:after="80"/><w:outlineLvl w:val="2"/></w:pPr><w:rPr><w:b/><w:sz w:val="26"/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Zitat"><w:name w:val="Quote"/><w:basedOn w:val="Standard"/><w:pPr><w:ind w:left="567"/></w:pPr><w:rPr><w:i/></w:rPr></w:style>
<w:style w:type="paragraph" w:styleId="Code"><w:name w:val="Code"/><w:basedOn w:val="Standard"/><w:pPr><w:spacing w:after="0"/></w:pPr><w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/><w:sz w:val="19"/></w:rPr></w:style>
<w:style w:type="table" w:styleId="Tabelle"><w:name w:val="Table Grid"/><w:tblPr><w:tblBorders>
<w:top w:val="single" w:sz="4" w:color="999999"/><w:left w:val="single" w:sz="4" w:color="999999"/><w:bottom w:val="single" w:sz="4" w:color="999999"/>
<w:right w:val="single" w:sz="4" w:color="999999"/><w:insideH w:val="single" w:sz="4" w:color="999999"/><w:insideV w:val="single" w:sz="4" w:color="999999"/>
</w:tblBorders><w:tblCellMar><w:left w:w="100" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>
</w:styles>"""


def als_docx(html_text, ziel: Path):
    koerper, tabelle = [], []
    erster_h1 = True

    def tabelle_raus():
        if not tabelle:
            return
        breite = max(len(z) for z in tabelle)
        xml = '<w:tbl><w:tblPr><w:tblStyle w:val="Tabelle"/><w:tblW w:w="5000" w:type="pct"/></w:tblPr><w:tblGrid>' + \
              "<w:gridCol/>" * breite + "</w:tblGrid>"
        for z in tabelle:
            xml += "<w:tr>"
            for i in range(breite):
                text, kopf = z[i] if i < len(z) else ("", False)
                xml += f"<w:tc><w:tcPr><w:tcW w:w=\"0\" w:type=\"auto\"/></w:tcPr>{_absatz([(text, kopf, False, False)])}</w:tc>"
            xml += "</w:tr>"
        koerper.append(xml + "</w:tbl>")
        koerper.append("<w:p/>")
        tabelle.clear()

    for art, ebene, teile in bloecke(html_text):
        if art == "tr":
            tabelle.append(teile)
            continue
        tabelle_raus()
        if art == "h1" and erster_h1:
            koerper.append(_absatz(teile, "Titel"))
            erster_h1 = False
        elif art.startswith("h") and len(art) == 2:
            stufe = min(3, max(1, int(art[1]) - (0 if erster_h1 else 1) or 1))
            koerper.append(_absatz(teile, f"berschrift{stufe}"))
        elif art.startswith("li:"):
            _, typ, nr = art.split(":")
            zeichen = f"{nr}.\t" if typ == "ol" else "•\t"
            koerper.append(_absatz([(zeichen, False, False, False)] + list(teile), None, 360 * max(1, ebene)))
        elif art == "pre":
            for z in "".join(t for t, *_ in teile).rstrip().split("\n"):
                koerper.append(_absatz([(z, False, False, True)], "Code"))
            koerper.append("<w:p/>")
        elif art == "blockquote":
            koerper.append(_absatz(teile, "Zitat"))
        else:
            koerper.append(_absatz(teile))
    tabelle_raus()

    dokument = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body>" + "".join(koerper) +
                '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1417" w:right="1417" w:bottom="1134" '
                'w:left="1417" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr></w:body></w:document>')
    typen = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
             '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
             '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                '</Relationships>')
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", typen)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", dokument)
        z.writestr("word/_rels/document.xml.rels", doc_rels)
        z.writestr("word/styles.xml", STILE)
    return ziel


# ------------------------------------------------------------------ PDF (Edge/Chrome ohne Fenster)
DRUCK_CSS = ("<style id=\"nova-druck\">@page{margin:16mm}@media print{html,body{height:auto!important;min-height:0!important;"
             "overflow:visible!important}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}</style>")


def als_pdf(index: Path, ziel: Path, browser: str, fuss: str = ""):
    """Druckt die Seite über das DevTools-Protokoll als PDF (A4). Der Befehl --print-to-pdf liefert bei
    neuerem Edge ohne Fehlermeldung keine Datei – darum wie beim Vorschaubild über CDP.
    fuss: HTML für die Fußzeile jeder Seite (pageNumber/totalPages als Klassen), leer = ohne."""
    import base64
    import json
    import os
    import sys
    import urllib.request
    from websockets.sync.client import connect
    if not browser:
        raise RuntimeError("Kein Edge/Chrome gefunden – PDF geht nicht")
    text = index.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"</head\s*>", text, re.I)
    text = text[:m.start()] + DRUCK_CSS + text[m.start():] if m else DRUCK_CSS + text
    druck = index.with_name(f"_nova_druck_{int(time.time() * 1000)}.html")   # gleicher Ordner → style.css passt
    profil = Path(tempfile.mkdtemp(prefix="nova_pdf_"))
    proc = ws = None
    try:
        druck.write_text(text, encoding="utf-8")
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               "--remote-debugging-port=0", f"--user-data-dir={profil}", "about:blank"]
        if sys.platform != "win32" and hasattr(os, "geteuid") and os.geteuid() == 0:
            cmd.insert(1, "--no-sandbox")
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        port_datei = profil / "DevToolsActivePort"
        for _ in range(100):
            if port_datei.exists() and port_datei.read_text().strip():
                break
            time.sleep(0.15)
        else:
            raise RuntimeError("Browser hat keinen DevTools-Port geöffnet")
        port = int(port_datei.read_text().split()[0])
        seiten = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5).read())
        seite = next(x for x in seiten if x.get("type") == "page")
        ws = connect(seite["webSocketDebuggerUrl"], max_size=200_000_000, open_timeout=10)
        nr = [0]

        def sende(methode, **params):
            nr[0] += 1
            ws.send(json.dumps({"id": nr[0], "method": methode, "params": params}))
            return nr[0]

        def warte(id_=None, bis=None, sek=30):
            ende = time.time() + sek
            while time.time() < ende:
                try:
                    msg = json.loads(ws.recv(timeout=max(0.05, ende - time.time())))
                except TimeoutError:
                    return None
                if (id_ is not None and msg.get("id") == id_) or (bis and msg.get("method") == bis):
                    return msg
            return None

        warte(id_=sende("Page.enable"), sek=5)
        sende("Page.navigate", url=druck.as_uri())
        warte(bis="Page.loadEventFired", sek=20)
        warte(sek=1.0)      # Schriften/Skripte kurz fertig werden lassen
        r = warte(id_=sende("Page.printToPDF", printBackground=True, preferCSSPageSize=True,
                            paperWidth=8.27, paperHeight=11.69, marginTop=0.6, marginBottom=0.6,
                            marginLeft=0.6, marginRight=0.6,
                            **({"displayHeaderFooter": True, "headerTemplate": "<span></span>",
                                "footerTemplate": fuss} if fuss else {})), sek=60)
        if not r or "result" not in r:
            raise RuntimeError("PDF wurde nicht erstellt")
        ziel.write_bytes(base64.b64decode(r["result"]["data"]))
        try:
            sende("Browser.close")
        except Exception:  # noqa: BLE001
            pass
    finally:
        if ws:
            try:
                ws.close()
            except Exception:  # noqa: BLE001
                pass
        if proc:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        druck.unlink(missing_ok=True)
        time.sleep(0.3)
        shutil.rmtree(profil, ignore_errors=True)
    if not ziel.exists() or ziel.stat().st_size < 500:
        raise RuntimeError("PDF wurde nicht erstellt")
    return ziel
