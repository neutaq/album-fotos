"""Hace las capturas del README con una colección de ejemplo, nunca con tus fotos.

    uv run --with playwright scripts/readme_capturas.py

Copia las fotos de ejemplo (fotos/unsplash-*.jpg, de download_sample_photos.py) a una carpeta temporal,
las indexa allí, busca sus caras, arranca la web con ese índice y guarda siete capturas en docs/capturas/.
"""

import os
import random
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
from playwright.sync_api import Page, sync_playwright

from photosearch.db import connect, vectors_table
from photosearch.embedder import VISION_TOKENS, Embedder
from photosearch.indexer import index_folder, scan_faces

SAMPLES = Path("fotos").resolve()
OUT = Path("docs/capturas").resolve()
PORT = 8765  # otro puerto, para no chocar con un photosearch serve abierto
URL = f"http://127.0.0.1:{PORT}/"
QUERY = "atardecer en la playa"
FOLDERS = {  # carpeta → frase con la que el modelo decide qué fotos van en ella
    "Animales": "un animal",
    "Ciudades": "calles y edificios de una ciudad",
    "Naturaleza/Bosque": "un bosque con árboles",
    "Naturaleza/Montaña": "montañas",
    "Naturaleza/Playa": "playa y mar",
    "Personas": "retrato de una persona",
    "Varios": "un objeto",
}
DESKTOP = {"viewport": {"width": 1440, "height": 900}}
MOBILE = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "is_mobile": True, "has_touch": True}


def build_demo() -> None:
    """Indexa las fotos de ejemplo en la carpeta actual y las reparte por temas, con fechas inventadas."""
    samples = sorted(SAMPLES.glob("unsplash-*.jpg"))
    if not samples:
        raise SystemExit("No hay fotos de ejemplo: lanza antes uv run scripts/download_sample_photos.py")
    Path("fotos").mkdir()
    for photo in samples:
        shutil.copy2(photo, "fotos")

    embedder = Embedder()
    index_folder(Path("fotos"), Path("data"), embedder=embedder)
    topics = np.stack([embedder.embed_query(text) for text in FOLDERS.values()])

    random.seed(7)  # siempre las mismas fechas, para que las capturas no cambien sin motivo
    db = connect("data/photos.db")
    rows = db.execute(f"SELECT id, path, embedding FROM photos JOIN {vectors_table(VISION_TOKENS)} ON photo_id = id").fetchall()
    for row in rows:
        vector = np.frombuffer(row["embedding"], dtype=np.float32)
        folder = Path("fotos", list(FOLDERS)[int(np.argmax(topics @ vector))])  # el tema más parecido
        folder.mkdir(parents=True, exist_ok=True)
        path = Path(row["path"]).rename(folder / Path(row["path"]).name)
        taken_at = datetime(2025, 3, 1) + timedelta(days=635 * random.random())  # de marzo de 2025 a noviembre de 2026
        db.execute(
            "UPDATE photos SET path = ?, taken_at = ? WHERE id = ?",
            (path.as_posix(), taken_at.isoformat(timespec="seconds"), row["id"]),
        )
    db.commit()
    db.close()
    scan_faces(Path("data"))  # con caras, el panel lateral enseña «Personas», como en un álbum de verdad


def wait_for_server(server: subprocess.Popen, seconds: int = 120) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise SystemExit("El servidor se ha cerrado al arrancar")
        try:
            urllib.request.urlopen(URL + "api/folders")
            return
        except OSError:  # todavía cargando el modelo
            time.sleep(1)
    raise SystemExit(f"El servidor no responde en {URL}")


def ready(page: Page) -> None:
    """Espera a que se vean las miniaturas de la primera pantalla."""
    page.wait_for_load_state("networkidle")
    page.wait_for_function("""() => {
        const visible = [...document.querySelectorAll("#grid img")].filter((img) => img.getBoundingClientRect().top < innerHeight);
        return visible.length > 0 && visible.every((img) => img.complete);
    }""")
    page.wait_for_timeout(700)  # el fundido de las miniaturas al aparecer


def open_page(browser, theme: str, options: dict) -> Page:
    context = browser.new_context(**options)
    context.add_init_script(f"localStorage.setItem('theme', '{theme}')")  # el tema que la web recuerda
    page = context.new_page()
    page.goto(URL)
    ready(page)
    return page


def open_folder(page: Page, name: str) -> None:
    page.locator("#tree summary", has_text=name).first.click()
    ready(page)


def enter_advanced(page: Page) -> None:
    """Como lo haría una persona: «Avanzado» y «Entrar» en el aviso. La web arranca siempre en el modo normal."""
    page.click("#advanced")
    page.click("#advanced-ask button[value=ok]")


def search(page: Page, text: str) -> None:
    for query in (text + "  ", text + " ", text):  # con una sola de calentamiento, la primera captura salía con 200 ms
        page.fill("#query", query)
        page.wait_for_timeout(1500)
    ready(page)


def shot(page: Page, name: str) -> None:
    page.screenshot(path=OUT / f"{name}.jpg", type="jpeg", quality=82)
    print(f"  docs/capturas/{name}.jpg")


def take_screenshots() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for theme, suffix in (("dark", "oscuro"), ("light", "claro")):
            page = open_page(browser, theme, DESKTOP)
            open_folder(page, "Naturaleza")  # abre la carpeta para que se vean sus hijas
            open_folder(page, "Playa")
            shot(page, f"carpetas-{suffix}")
            page.click("#all")
            ready(page)
            enter_advanced(page)  # las búsquedas, con tokens y puntuaciones; las carpetas, en el modo normal
            page.click("#scores")
            search(page, QUERY)
            shot(page, f"busqueda-{suffix}")
            page.context.close()

        page = open_page(browser, "dark", DESKTOP)
        search(page, QUERY)
        page.locator("#grid .card").first.click()
        page.wait_for_timeout(1200)  # la animación del visor y la foto original
        shot(page, "visor")
        page.context.close()

        page = open_page(browser, "light", MOBILE)
        shot(page, "movil-inicio")
        page.click("#menu")
        page.wait_for_timeout(600)  # el panel entra deslizándose
        shot(page, "movil-carpetas")
        browser.close()


def port_is_free() -> bool:
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", PORT)) != 0  # 0: alguien ha contestado


def main() -> None:
    if not port_is_free():  # si no, las capturas podrían salir de otra web, con otras fotos
        raise SystemExit(f"Ya hay algo escuchando en el puerto {PORT}: ciérralo antes")
    OUT.mkdir(parents=True, exist_ok=True)
    home = Path.cwd()
    with tempfile.TemporaryDirectory() as demo:
        os.chdir(demo)  # el índice guarda rutas relativas a la carpeta de trabajo
        server = None
        try:
            build_demo()
            server = subprocess.Popen(
                [shutil.which("photosearch"), "serve", "--port", str(PORT)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            wait_for_server(server)
            print("Capturas:")
            take_screenshots()
        finally:
            if server:
                server.terminate()
                server.wait()
            os.chdir(home)  # Windows no deja borrar la carpeta en la que se está


if __name__ == "__main__":
    main()
