# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright", "pypdf"]
# ///
"""Genera explicacion/manual.pdf: todo el manual en un PDF con enlaces internos e índice.

    uv run scripts/manual_pdf.py

La primera vez puede hacer falta instalar el navegador: uv run --with playwright playwright install chromium
"""

import io
import re
from pathlib import Path

from playwright.sync_api import sync_playwright
from pypdf import PdfReader

MANUAL = Path("explicacion")
OUT = MANUAL / "manual.pdf"

PRINT_CSS = """
@page { size: A4; margin: 16mm 14mm 18mm; }
html, body { background: #fff; }
body { font-size: 10.5pt; }
.layout { display: block; max-width: none; }
main.content { max-width: none; padding: 0; margin: 0; }
section.page { break-before: page; }
h1, h2, h3, h4 { break-after: avoid; }
.box, .cards a, tr, .steps li, dl.lines dd { break-inside: avoid; }
figure.code, figure.diagram, .table-wrap, pre.shell { overflow: visible; }
figure.code pre { overflow: visible; font-size: 8.5pt; }
figure.code .ln { white-space: pre-wrap; word-break: break-all; padding-left: 4.8em; text-indent: -4.8em; }
pre.shell { white-space: pre-wrap; font-size: 8.5pt; }
figure.diagram svg { max-width: 100%; height: auto; }
.cover { break-after: page; padding-top: 30mm; }
.cover-title { margin: 0 0 16px; font-size: 30pt; font-weight: 700; line-height: 1.15; }
.toc { break-before: page; }
.toc h2 { margin-top: 0; }
.toc h3 { margin: 12px 0 2px; font-size: 11pt; }
.toc ol { margin: 0; padding: 0; list-style: none; }
.toc li a { display: flex; gap: 8px; padding: 1px 0; font-size: 10pt; color: inherit; text-decoration: none; }
.toc li a .dots { flex: 1; border-bottom: 1px dotted #aaa; margin-bottom: 5px; }
"""

FOOTER = (
    '<div style="width:100%;font:8px sans-serif;color:#888;text-align:center">'
    '<span class="pageNumber"></span> / <span class="totalPages"></span></div>'
)


def pages_in_order() -> list[dict]:
    """El mismo orden y los mismos grupos que el menú lateral (array PAGES de manual.js)."""
    js = (MANUAL / "manual.js").read_text()
    entries = re.findall(r'\{ group: "([^"]+)", file: "([^"]+)", label: "([^"]+)"', js)
    return [{"group": g, "file": f, "label": l, "anchor": "p-" + f.removesuffix(".html")} for g, f, l in entries]


def page_content(browser, page_info: dict) -> str:
    """Abre la página como en el navegador, deja que manual.js la complete y devuelve su contenido."""
    page = browser.new_page()
    page.goto((MANUAL / page_info["file"]).resolve().as_uri())
    page.wait_for_load_state("load")
    page.evaluate("document.querySelector('.pager')?.remove()")  # en un PDF sobra «anterior / siguiente»
    html = page.inner_html("main.content")
    page.close()
    return html


def internal_links(html: str, anchors: dict[str, str]) -> str:
    """href="db.html" → href="#p-db": los enlaces entre páginas saltan dentro del PDF."""
    return re.sub(r'href="([\w.-]+\.html)"', lambda m: f'href="#{anchors[m.group(1)]}"' if m.group(1) in anchors else m.group(0), html)


def build_html(pages: list[dict], bodies: list[str], numbers: dict[str, int]) -> str:
    toc, group = [], None
    for p in pages:
        if p["group"] != group:
            group = p["group"]
            toc.append(f"</ol><h3>{group}</h3><ol>")
        number = numbers.get(p["anchor"], "")
        toc.append(f'<li><a href="#{p["anchor"]}"><span>{p["label"]}</span><span class="dots"></span><span>{number}</span></a></li>')
    sections = "".join(f'<section class="page" id="{p["anchor"]}">{body}</section>' for p, body in zip(pages, bodies))
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>Manual · Probando EmbeddingGemma 2 · Álbum de fotos</title>
<style>{(MANUAL / "estilo.css").read_text()}{PRINT_CSS}</style></head>
<body><div class="layout"><main class="content">
<div class="cover"><p class="crumb">Manual del código</p><p class="cover-title">Probando EmbeddingGemma 2 · Álbum de fotos</p>
<p class="lede">Buscador de fotos en local con lenguaje natural. Todo el manual en un solo documento: los enlaces llevan a su página y el índice de marcadores del lector permite saltar a cualquier apartado.</p></div>
<nav class="toc"><h2>Índice</h2><ol>{"".join(toc)}</ol></nav>
{sections}
</main></div></body></html>"""


def toc_page_numbers(pdf: bytes) -> dict[str, int]:
    """Chromium guarda cada id enlazado como un destino con nombre («/p-db»): de ahí sale su página."""
    reader = PdfReader(io.BytesIO(pdf))
    return {name.lstrip("/"): reader.get_destination_page_number(dest) + 1 for name, dest in reader.named_destinations.items()}


def render(browser, html: str) -> bytes:
    page = browser.new_page()
    page.emulate_media(media="print", color_scheme="light")  # el modo claro, aunque el sistema esté en oscuro
    page.set_content(html, wait_until="load")
    pdf = page.pdf(
        format="A4",
        print_background=True,
        outline=True,  # marcadores del lector, a partir de los títulos
        tagged=True,
        display_header_footer=True,
        header_template="<div></div>",
        footer_template=FOOTER,
        margin={"top": "16mm", "bottom": "18mm", "left": "14mm", "right": "14mm"},
    )
    page.close()
    return pdf


def main() -> None:
    pages = pages_in_order()
    anchors = {p["file"]: p["anchor"] for p in pages}
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(color_scheme="light")
        bodies = [internal_links(page_content(context, p), anchors) for p in pages]
        draft = render(context, build_html(pages, bodies, {}))  # primera pasada: sin números en el índice
        numbers = toc_page_numbers(draft)
        OUT.write_bytes(render(context, build_html(pages, bodies, numbers)))  # segunda: ya con ellos
        browser.close()
    print(f"{OUT}: {len(PdfReader(OUT).pages)} páginas, {len(pages)} apartados")


if __name__ == "__main__":
    main()
