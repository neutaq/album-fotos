"""Paso 5 · El ejecutable: arranca la web y abre el navegador.

Es lo que hace Album_fotos.exe al darle doble clic. Trabaja en la carpeta del
ejecutable, donde están fotos/ y data/, y usa el modelo que lleva dentro, sin conexión.
Cerrar la ventana apaga el servidor. Con --comprobar, carga todo, hace una búsqueda y sale.
"""

import json
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import urlopen

HOST = "127.0.0.1"  # no «localhost»: en Windows puede ir primero a ::1, donde el servidor no escucha
PORT = 8001
URL = f"http://{HOST}:{PORT}"
NO_WRITE = """esta carpeta no deja guardar archivos (pasa, por ejemplo, en «Archivos de programa»).
Mueve la carpeta del álbum a Documentos o al Escritorio y vuelve a abrirlo."""


def prepare() -> None:
    """Antes de importar la aplicación, que lee estas variables al cargarse."""
    if getattr(sys, "frozen", False):  # dentro del ejecutable de PyInstaller
        os.chdir(Path(sys.executable).parent)  # con un acceso directo, la carpeta de trabajo podría ser otra
        os.environ["PHOTOSEARCH_MODEL"] = str(Path(sys._MEIPASS) / "modelo")
        os.environ["PHOTOSEARCH_FACES"] = str(Path(sys._MEIPASS) / "modelo-caras")
        os.environ["HF_HUB_OFFLINE"] = "1"  # nada de internet: el modelo va dentro
    try:  # el álbum guarda data/ junto al ejecutable: mejor saberlo antes de cargar nada
        Path("fotos").mkdir(exist_ok=True)
        probe = Path("prueba-escritura.tmp")
        probe.touch()
        probe.unlink()
    except PermissionError:  # en Windows, «[WinError 5] Acceso denegado», que no dice qué hacer
        raise RuntimeError(NO_WRITE) from None


def ours_running() -> bool:
    """¿Ya hay un álbum en marcha en el puerto? Pasa si se abre el ejecutable dos veces."""
    try:
        with urlopen(f"{URL}/api/tokens", timeout=2) as response:
            return "options" in json.load(response)
    except (OSError, ValueError):
        return False


def port_is_free() -> bool:
    with socket.socket() as sock:
        return sock.connect_ex((HOST, PORT)) != 0  # nadie contesta: libre


def open_when_ready(server) -> None:
    while not server.started:  # uvicorn lo pone a True cuando el modelo ya está cargado y escucha
        time.sleep(0.2)
    print(f"\nListo: {URL}\nPara apagar el álbum, cierra esta ventana.\n")
    webbrowser.open(URL)


def serve() -> None:
    if ours_running():
        print("El álbum ya estaba abierto: abro el navegador.")
        webbrowser.open(URL)
        return
    if not port_is_free():
        raise RuntimeError(f"Otro programa está usando el puerto {PORT}. Ciérralo y vuelve a abrir el álbum.")

    print("Cargando el álbum de fotos… La primera vez puede tardar un minuto.")
    import uvicorn

    from .app import app

    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, log_level="warning"))
    threading.Thread(target=open_when_ready, args=(server,), daemon=True).start()
    try:
        server.run()
    except SystemExit:  # uvicorn sale así si la web no arranca, y main() no lo vería como un error
        raise RuntimeError("la web no ha arrancado (el motivo está escrito arriba)") from None


def check() -> None:
    """Lo que hace el script de empaquetado con el ejecutable recién hecho: todo funciona sin la web."""
    import tempfile

    import numpy as np
    from PIL import Image

    from . import db as store
    from . import people
    from .embedder import VISION_TOKENS, Embedder
    from .faces import CROP, TEMPLATE, FaceFinder

    embedder = Embedder()
    vector = embedder.embed_images([Image.new("RGB", (64, 48), "gray")])[0]
    finder, gray = FaceFinder(), Image.new("RGB", (640, 480), "gray")
    finder.find(gray)  # aquí no hay caras, así que AuraFace se prueba aparte, con un recorte gris
    face = finder.embed(np.full((CROP, CROP, 3), 128, np.uint8), TEMPLATE)
    with tempfile.TemporaryDirectory() as folder:
        db = store.connect(Path(folder) / "prueba.db")  # carga sqlite-vec
        store.ensure_vectors(db, VISION_TOKENS)
        store.add_vector(db, VISION_TOKENS, store.add_photo(db, "fotos/gris.jpg", None, 4 / 3), vector)
        found = store.search(db, embedder.embed_query("una foto gris"), k=1)
        box = {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2, "score": 0.9, "size": 60}
        store.save_faces(db, found[0]["id"], [{**box, "vector": face}, {**box, "vector": face}], "prueba")
        grouped = people.groups(db)  # scikit-learn (DBSCAN): las dos caras iguales, en un solo grupo
        db.close()  # antes de borrar la carpeta: en Windows no se borra un fichero abierto
    print(f"Comprobación correcta: modelo en {embedder.device}, sqlite-vec, búsqueda ({found[0]['score']:.3f}), caras ({len(face)} números) y grupos ({len(grouped)})")


def main() -> None:
    try:
        prepare()  # dentro: en una carpeta sin permiso de escritura, avisa con NO_WRITE
        check() if "--comprobar" in sys.argv else serve()
    except Exception as error:  # en Windows la ventana se cerraría sin dejar leer el error
        print(f"\nNo se ha podido abrir el álbum: {error}")
        if "--comprobar" in sys.argv:
            raise
        input("Pulsa Intro para cerrar esta ventana.")


if __name__ == "__main__":
    main()
