"""Línea de comandos: `photosearch try | index | serve`."""

import argparse
import time
from pathlib import Path

TOKENS_HELP = "tokens por imagen: 70 (el de partida), 140, 280, 560 o 1120"


def cmd_try(args: argparse.Namespace) -> None:
    """Compara un texto con unas cuantas fotos, sin base de datos de por medio."""
    from PIL import Image

    from .embedder import TOKEN_OPTIONS, VISION_TOKENS, Embedder

    tokens = VISION_TOKENS if args.tokens is None else args.tokens  # con «or», un 0 pasaría a ser 70 sin avisar
    if tokens not in TOKEN_OPTIONS:
        raise SystemExit(f"El modelo no admite {tokens} tokens por imagen")
    start = time.perf_counter()
    embedder = Embedder()
    print(f"Modelo cargado en {time.perf_counter() - start:.1f} s\n")

    query = embedder.embed_query(args.text)
    preview = ", ".join(f"{x:.3f}" for x in query[:5])
    print(f"«{args.text}» → {len(query)} números: [{preview}, …]\n")

    images = [Image.open(path).convert("RGB") for path in args.photos]
    vectors = embedder.embed_images(images, tokens)

    # Los vectores están normalizados: el producto escalar es la similitud coseno
    scores = vectors @ query
    for score, path in sorted(zip(scores, args.photos), reverse=True):
        print(f"  {score:.3f}  {path}")


def cmd_index(args: argparse.Namespace) -> None:
    from .indexer import index_folder, scan_faces

    try:
        index_folder(Path(args.folder), Path(args.data), tokens=args.tokens)
        if not args.no_faces:
            scan_faces(Path(args.data))
    except (FileNotFoundError, ValueError) as error:  # carpeta que no existe o fuera de la de trabajo, o tokens no válidos
        raise SystemExit(error)


def cmd_serve(args: argparse.Namespace) -> None:
    import os

    import uvicorn

    os.environ["PHOTOSEARCH_DATA"] = args.data
    uvicorn.run("photosearch.app:app", host="127.0.0.1", port=args.port)


def main() -> None:
    parser = argparse.ArgumentParser(prog="photosearch")
    parser.add_argument("--data", default="data", help="carpeta del índice y las miniaturas")
    commands = parser.add_subparsers(dest="command", required=True)

    try_cmd = commands.add_parser("try", help="compara un texto con unas fotos")
    try_cmd.add_argument("text")
    try_cmd.add_argument("photos", nargs="+")
    try_cmd.add_argument("--tokens", type=int, help=TOKENS_HELP)
    try_cmd.set_defaults(func=cmd_try)

    index_cmd = commands.add_parser("index", help="indexa una carpeta de fotos")
    index_cmd.add_argument("folder", nargs="?", default="fotos", help="por defecto, fotos")
    index_cmd.add_argument("--tokens", type=int, help=f"{TOKENS_HELP}; además de poner al día los que ya hay")
    index_cmd.add_argument("--no-faces", action="store_true", help="no buscar caras")
    index_cmd.set_defaults(func=cmd_index)

    serve_cmd = commands.add_parser("serve", help="arranca la web en http://127.0.0.1:8001")
    serve_cmd.add_argument("--port", type=int, default=8001)
    serve_cmd.set_defaults(func=cmd_serve)

    args = parser.parse_args()
    args.func(args)
