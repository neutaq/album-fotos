"""Genera el ejecutable de Windows: dist/Album_fotos/ y dist/Album_fotos.zip.

En Windows, en la carpeta del proyecto:

    uv run --group exe scripts/build_exe.py

Lleva dentro Python, las bibliotecas, la web y los modelos (unos 1,8 GB), así que funciona sin
conexión. En Windows, el torch de PyPI es solo para el procesador: justo lo que necesita un PC
sin tarjeta gráfica NVIDIA, y ocupa mucho menos. PyInstaller no hace ejecutables para otro
sistema: en Linux sale un ejecutable de Linux, que sirve para probar.
"""

import os
import re
import shutil
import subprocess
import sys
from importlib import metadata
from pathlib import Path

from huggingface_hub import hf_hub_download, snapshot_download

from photosearch.embedder import MODEL_ID, MODEL_REVISION
from photosearch.faces import AURAFACE_FILE, AURAFACE_ID, AURAFACE_REVISION

NAME = "Album_fotos"
ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DIST = ROOT / "dist"
APP = DIST / NAME
EXE = APP / (NAME + (".exe" if sys.platform == "win32" else ""))
STATIC = ROOT / "src" / "photosearch" / "static"
MODELS = ROOT / "src" / "photosearch" / "models"
BUILD_ONLY = {"pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile", "pywin32-ctypes", "macholib"}
LICENSE_FILE = re.compile(r"LICEN[CS]E|COPYING|NOTICE", re.IGNORECASE)

README = f"""ÁLBUM DE FOTOS

Busca en tus fotos escribiendo lo que quieres ver: «un perro en la playa», «la tarta de
cumpleaños». También encuentra las caras: les pones nombre y el álbum reconoce a cada
persona en las demás fotos. Todo se queda en este ordenador: no se envía nada a internet.

1. Copia tus fotos en la carpeta «fotos» (puede tener subcarpetas).
2. Haz doble clic en {NAME}.exe. Se abre una ventana negra y, al poco, el navegador.
3. La primera vez, pulsa «Actualizar fotos» para que el álbum mire tus fotos. Tarda un rato:
   en un ordenador normal, entre 15 y 25 minutos por cada 1.000 fotos (primero las fotos y
   después las caras; mientras busca las caras ya puedes usar el álbum). Solo hay que
   hacerlo una vez; después, solo mira las fotos nuevas.
   Si luego añades fotos o carpetas, vuelve a pulsar «Actualizar fotos»: hasta entonces
   no salen en el álbum ni en la lista de carpetas.
4. Para poner nombres, pulsa «Poner nombres» en el panel de la izquierda. El álbum
   enseña grupos de caras parecidas y pregunta «¿Quién es?». Con cada nombre busca a esa
   persona en las demás fotos. Después, pulsa a una persona para ver todas sus fotos.
5. Para apagar el álbum, cierra la ventana negra.

La primera vez, Windows puede decir «Windows protegió su PC», porque el programa no está
firmado. Pulsa «Más información» y luego «Ejecutar de todas formas».

Deja esta carpeta en Documentos o en el Escritorio: en «Archivos de programa» no funciona,
porque Windows no deja guardar nada ahí.
No saques {NAME}.exe de esta carpeta: necesita la carpeta «_internal» que tiene al lado.
Las fotos ya revisadas, las caras y los nombres se guardan en la carpeta «data», que se
crea sola. Contiene datos de tu familia: no la compartas ni la subas a internet.
Las licencias de los programas que lleva dentro están en la carpeta «licencias».
"""


def torchvision_libraries() -> list[str]:
    """Desde la 0.29, la parte compilada de torchvision se llama _C_stable y la receta de PyInstaller no la ve."""
    import torchvision

    folder = Path(torchvision.__file__).parent
    found = [f for f in folder.iterdir() if f.suffix in (".so", ".pyd", ".dll")]
    return [arg for f in found for arg in ("--add-binary", f"{f}{os.pathsep}torchvision")]  # sin ella, falla torchvision::nms


def build(model: Path, faces: Path) -> None:
    entry = BUILD / "album.py"  # PyInstaller necesita un script; el código está en el paquete
    entry.parent.mkdir(exist_ok=True)
    entry.write_text("from photosearch.launcher import main\n\nmain()\n", encoding="utf-8")
    subprocess.run(
        [
            sys.executable, "-m", "PyInstaller", str(entry),
            "--name", NAME,
            "--noconfirm", "--clean",
            "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"), "--specpath", str(BUILD),
            "--add-data", f"{model}{os.pathsep}modelo",  # dentro de _internal/modelo
            "--add-data", f"{faces}{os.pathsep}modelo-caras",  # AuraFace y su licencia
            "--collect-data", "photosearch",  # static/: la web; models/: YuNet
            "--collect-all", "sqlite_vec",  # la extensión vec0 (.dll en Windows, .so en Linux)
            "--exclude-module", "triton",  # compilador para GPU NVIDIA (casi 1 GB); en Windows ni se instala
            *torchvision_libraries(),
        ],
        check=True,
    )


def licenses() -> None:
    """MIT, BSD y Apache piden que cada copia lleve su aviso: se copian los de todo lo que va dentro."""
    folder = APP / "licencias"
    folder.mkdir(parents=True, exist_ok=True)
    index = ["Licencias de lo que lleva el álbum. El propio álbum: LICENSE.txt, en la carpeta de arriba.", ""]
    for dist in sorted(metadata.distributions(), key=lambda d: d.metadata["Name"].lower()):
        name = dist.metadata["Name"]
        if name.lower() in BUILD_ONLY or name == "album-fotos":  # PyInstaller no va dentro; el álbum ya está en LICENSE.txt
            continue
        kind = dist.metadata.get("License-Expression") or dist.metadata.get("License") or "ver sus ficheros"
        index.append(f"{name} {dist.version}: {kind.splitlines()[0]}")
        for file in dist.files or []:
            if LICENSE_FILE.search(file.name) and file.suffix != ".py":
                target = folder / name / file  # con su ruta: torch trae muchos LICENSE de terceros
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(file.locate(), target)
    python = sorted((p for p in Path(sys.base_prefix).rglob("LICENSE.txt") if "site-packages" not in p.parts), key=lambda p: len(p.parts))
    for source, target in [(STATIC / "LICENSE-lucide.txt", "Lucide.txt"), (STATIC / "fonts" / "OFL.txt", "Inter.txt"), (MODELS / "LICENSE-yunet.txt", "YuNet.txt"), *[(p, "Python.txt") for p in python[:1]]]:
        shutil.copy(source, folder / target)
    index += ["", "Python: Python.txt (o https://docs.python.org/3/license.html) · Lucide: Lucide.txt · Inter: Inter.txt",
              f"Modelo {MODEL_ID}: Apache-2.0; su ficha está en _internal/modelo/README.md",
              "YuNet (encuentra las caras): YuNet.txt",
              f"Modelo {AURAFACE_ID} (reconoce las caras): Apache-2.0; su licencia está en _internal/modelo-caras/LICENSE.md"]
    (folder / "LEEME.txt").write_text("\n".join(index) + "\n", encoding="utf-8-sig")


def finish() -> None:
    (APP / "fotos").mkdir(exist_ok=True)
    (APP / "LEEME.txt").write_text(README, encoding="utf-8-sig")  # con BOM: el Bloc de notas antiguo lo lee bien
    shutil.copy(ROOT / "LICENSE", APP / "LICENSE.txt")
    licenses()
    print("\nComprobando el ejecutable…", flush=True)  # sin flush saldría después de lo que escribe el ejecutable
    subprocess.run([str(EXE), "--comprobar"], check=True)
    print("Comprimiendo (unos minutos)…", flush=True)
    shutil.make_archive(str(DIST / NAME), "zip", DIST, NAME)


def main() -> None:
    print(f"Modelo {MODEL_ID} (versión {MODEL_REVISION[:7]})…", flush=True)
    model = Path(snapshot_download(MODEL_ID, revision=MODEL_REVISION))  # la primera vez lo descarga, 1,5 GB
    faces = BUILD / "modelo-caras"  # solo el fichero que se usa: el repositorio trae otros 170 MB
    faces.mkdir(parents=True, exist_ok=True)
    for name in (AURAFACE_FILE, "LICENSE.md"):
        shutil.copy(hf_hub_download(AURAFACE_ID, name, revision=AURAFACE_REVISION), faces)
    build(model, faces)
    finish()
    size = sum(f.stat().st_size for f in APP.rglob("*") if f.is_file()) / 1e9
    gb = f"{size:.1f}".replace(".", ",")  # coma decimal
    print(f"\nHecho: {APP} ({gb} GB) y {DIST / NAME}.zip")


if __name__ == "__main__":
    main()
