"""Genera el ejecutable de Windows: dist/Album_fotos_gemma2/ y dist/Album_fotos_gemma2.zip.

En Windows, en la carpeta del proyecto:

    uv run --group exe scripts/build_exe.py

Lleva dentro Python, las bibliotecas, la web y el modelo (unos 1,5 GB), así que funciona sin
conexión. En Windows, el torch de PyPI es solo para el procesador: justo lo que necesita un PC
sin tarjeta gráfica NVIDIA, y ocupa mucho menos. PyInstaller no hace ejecutables para otro
sistema: en Linux sale un ejecutable de Linux, que sirve para probar.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

from photosearch.embedder import MODEL_ID, MODEL_REVISION

NAME = "Album_fotos_gemma2"
ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DIST = ROOT / "dist"
APP = DIST / NAME
EXE = APP / (NAME + (".exe" if sys.platform == "win32" else ""))

README = f"""ÁLBUM DE FOTOS · Probando EmbeddingGemma 2

Busca en tus fotos escribiendo lo que quieres ver: «un perro en la playa», «la tarta de
cumpleaños». Todo se queda en este ordenador: no se envía nada a internet.

1. Copia tus fotos en la carpeta «fotos» (puede tener subcarpetas).
2. Haz doble clic en {NAME}.exe. Se abre una ventana negra y, al poco, el navegador.
3. La primera vez, pulsa «Actualizar fotos» para que el álbum mire tus fotos. Tarda un rato:
   en un ordenador normal, entre 10 y 20 minutos por cada 1.000 fotos. Solo hay que
   hacerlo una vez; después, solo mira las fotos nuevas.
4. Para apagar el álbum, cierra la ventana negra.

La primera vez, Windows puede decir «Windows protegió su PC», porque el programa no está
firmado. Pulsa «Más información» y luego «Ejecutar de todas formas».

No saques {NAME}.exe de esta carpeta: necesita la carpeta «_internal» que tiene al lado.
Las fotos ya revisadas se guardan en la carpeta «data», que se crea sola.
"""


def torchvision_libraries() -> list[str]:
    """Desde la 0.29, la parte compilada de torchvision se llama _C_stable y la receta de PyInstaller no la ve."""
    import torchvision

    folder = Path(torchvision.__file__).parent
    found = [f for f in folder.iterdir() if f.suffix in (".so", ".pyd", ".dll")]
    return [arg for f in found for arg in ("--add-binary", f"{f}{os.pathsep}torchvision")]  # sin ella, falla torchvision::nms


def build(model: Path) -> None:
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
            "--collect-data", "photosearch",  # static/: la web
            "--collect-all", "sqlite_vec",  # la extensión vec0 (.dll en Windows, .so en Linux)
            "--exclude-module", "triton",  # compilador para GPU NVIDIA (casi 1 GB); en Windows ni se instala
            *torchvision_libraries(),
        ],
        check=True,
    )


def finish() -> None:
    (APP / "fotos").mkdir(exist_ok=True)
    (APP / "LEEME.txt").write_text(README, encoding="utf-8-sig")  # con BOM: el Bloc de notas antiguo lo lee bien
    shutil.copy(ROOT / "LICENSE", APP / "LICENSE.txt")
    print("\nComprobando el ejecutable…", flush=True)  # sin flush saldría después de lo que escribe el ejecutable
    subprocess.run([str(EXE), "--comprobar"], check=True)
    print("Comprimiendo (unos minutos)…", flush=True)
    shutil.make_archive(str(DIST / NAME), "zip", DIST, NAME)


def main() -> None:
    print(f"Modelo {MODEL_ID} (versión {MODEL_REVISION[:7]})…", flush=True)
    model = Path(snapshot_download(MODEL_ID, revision=MODEL_REVISION))  # la primera vez lo descarga, 1,5 GB
    build(model)
    finish()
    size = sum(f.stat().st_size for f in APP.rglob("*") if f.is_file()) / 1e9
    gb = f"{size:.1f}".replace(".", ",")  # coma decimal
    print(f"\nHecho: {APP} ({gb} GB) y {DIST / NAME}.zip")


if __name__ == "__main__":
    main()
