"""Paso 2 · La base de datos: SQLite + sqlite-vec.

Una tabla normal con los datos de cada foto y una tabla virtual (vec0) con su vector.
Todo vive en un único archivo, sin servidor.
"""

import sqlite3
from pathlib import Path

import numpy as np
import sqlite_vec

from .embedder import DIMS

MAX_K = 4096  # sqlite-vec no devuelve más vecinos en una consulta

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS photos (
    id        INTEGER PRIMARY KEY,
    path      TEXT NOT NULL UNIQUE,
    taken_at  TEXT,
    ratio     REAL
);

CREATE VIRTUAL TABLE IF NOT EXISTS photo_vectors USING vec0(
    photo_id  INTEGER PRIMARY KEY,
    embedding FLOAT[{DIMS}] distance_metric=cosine
);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.enable_load_extension(True)
    sqlite_vec.load(db)  # añade a SQLite los tipos y funciones de vectores
    db.enable_load_extension(False)
    db.executescript(SCHEMA)
    if "ratio" not in [column["name"] for column in db.execute("PRAGMA table_info(photos)")]:
        db.execute("ALTER TABLE photos ADD COLUMN ratio REAL")  # las bases de datos de antes no la tienen
    return db


def add_photo(db: sqlite3.Connection, path: str, taken_at: str | None, vector: np.ndarray, ratio: float | None = None) -> int:
    cursor = db.execute("INSERT INTO photos (path, taken_at, ratio) VALUES (?, ?, ?)", (path, taken_at, ratio))
    db.execute(
        "INSERT INTO photo_vectors (photo_id, embedding) VALUES (?, ?)",
        (cursor.lastrowid, vector.astype(np.float32)),
    )
    return cursor.lastrowid


def delete_photo(db: sqlite3.Connection, photo_id: int) -> None:
    db.execute("DELETE FROM photo_vectors WHERE photo_id = ?", (photo_id,))
    db.execute("DELETE FROM photos WHERE id = ?", (photo_id,))


def search(db: sqlite3.Connection, vector: np.ndarray, k: int = 30, exclude: int | None = None) -> list[dict]:
    """Las k fotos más cercanas al vector. Distancia coseno: 0 es idéntico."""
    rows = db.execute(
        """
        WITH nearest AS (
            SELECT photo_id, distance
            FROM photo_vectors
            WHERE embedding MATCH ? AND k = ?
        )
        SELECT photos.id, photos.path, photos.taken_at, photos.ratio, nearest.distance
        FROM nearest
        JOIN photos ON photos.id = nearest.photo_id
        ORDER BY nearest.distance
        """,
        (vector.astype(np.float32), min(k + 1, MAX_K)),  # +1 por si hay que quitar la propia foto
    ).fetchall()
    results = [
        {"id": r["id"], "path": r["path"], "taken_at": r["taken_at"], "ratio": r["ratio"], "score": round(1 - r["distance"], 4)}
        for r in rows
        if r["id"] != exclude
    ]
    return results[:k]


def get_vector(db: sqlite3.Connection, photo_id: int) -> np.ndarray | None:
    row = db.execute("SELECT embedding FROM photo_vectors WHERE photo_id = ?", (photo_id,)).fetchone()
    return np.frombuffer(row["embedding"], dtype=np.float32) if row else None


def get_photo(db: sqlite3.Connection, photo_id: int) -> sqlite3.Row | None:
    return db.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()


def indexed_paths(db: sqlite3.Connection) -> dict[str, int]:
    return {row["path"]: row["id"] for row in db.execute("SELECT id, path FROM photos")}


def missing_ratios(db: sqlite3.Connection) -> list[int]:
    return [row["id"] for row in db.execute("SELECT id FROM photos WHERE ratio IS NULL")]


def set_ratio(db: sqlite3.Connection, photo_id: int, ratio: float) -> None:
    db.execute("UPDATE photos SET ratio = ? WHERE id = ?", (ratio, photo_id))


def latest(db: sqlite3.Connection, limit: int = 60, offset: int = 0) -> list[dict]:
    rows = db.execute(
        "SELECT id, path, taken_at, ratio FROM photos ORDER BY taken_at IS NULL, taken_at DESC, id DESC LIMIT ? OFFSET ?",
        (limit, offset),
    ).fetchall()
    return [dict(row) for row in rows]


def count_photos(db: sqlite3.Connection) -> int:
    return db.execute("SELECT COUNT(*) FROM photos").fetchone()[0]


def folder_photos(db: sqlite3.Connection, folder: str) -> list[dict]:
    """Las fotos que están justo en la carpeta, sin las de sus subcarpetas."""
    prefix = folder + "/"
    rows = db.execute(
        """
        SELECT id, path, taken_at, ratio FROM photos
        WHERE substr(path, 1, ?) = ? AND instr(substr(path, ?), '/') = 0
        ORDER BY taken_at IS NULL, taken_at, path
        """,
        (len(prefix), prefix, len(prefix) + 1),  # sin LIKE: «_» y «%» en un nombre harían de comodines
    ).fetchall()
    return [dict(row) for row in rows]


def folder_tree(db: sqlite3.Connection, root: str) -> dict:
    """Las carpetas de root que tienen fotos indexadas, sacadas de las rutas guardadas."""
    tree = {"name": root, "path": root, "count": 0, "children": {}}
    for path in indexed_paths(db):
        if not path.startswith(root + "/"):
            continue
        node = tree
        for name in path[len(root) + 1 :].split("/")[:-1]:  # las carpetas, sin el nombre del fichero
            child = {"name": name, "path": f"{node['path']}/{name}", "count": 0, "children": {}}
            node = node["children"].setdefault(name, child)
        node["count"] += 1  # fotos justo en esta carpeta
    return sorted_tree(tree)


def sorted_tree(node: dict) -> dict:
    """Pasa los hijos de diccionario (para encontrarlos rápido) a lista ordenada por nombre."""
    children = sorted(node["children"].values(), key=lambda child: child["name"].casefold())
    return {**node, "children": [sorted_tree(child) for child in children]}


if __name__ == "__main__":
    import json

    # Prueba sin modelo: tres vectores al azar en una base de datos en memoria
    db = connect(":memory:")
    print("sqlite-vec", db.execute("SELECT vec_version()").fetchone()[0])

    rng = np.random.default_rng(0)
    vectors = rng.normal(size=(3, DIMS))
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    paths = ["fotos/gato.jpg", "fotos/viajes/playa.jpg", "fotos/viajes/2024/roma.jpg"]
    for path, vector in zip(paths, vectors):
        add_photo(db, path, None, vector, ratio=4 / 3)

    query = vectors[1] + 0.01 * rng.normal(size=DIMS)  # casi igual que la foto 1
    for result in search(db, query / np.linalg.norm(query), k=3):
        print(f"  {result['score']:.3f}  {result['path']}  (proporción {result['ratio']:.2f})")

    print(json.dumps(folder_tree(db, "fotos"), indent=2, ensure_ascii=False))  # el árbol de carpetas
    print([photo["path"] for photo in folder_photos(db, "fotos/viajes")])  # sin las de viajes/2024
