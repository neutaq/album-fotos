"""Paso 2 · La base de datos: SQLite + sqlite-vec.

Una tabla normal con los datos de cada foto y una tabla virtual (vec0) con sus vectores
por cada número de tokens que se haya calculado. Todo vive en un único archivo, sin servidor.
"""

import sqlite3
from pathlib import Path

import numpy as np
import sqlite_vec

from .embedder import DIMS, TOKEN_OPTIONS, VISION_TOKENS

MAX_K = 4096  # sqlite-vec no devuelve más vecinos en una consulta
OLD_TOKENS = 70  # la tabla photo_vectors de antes siempre se calculó con 70 tokens

SCHEMA = """
CREATE TABLE IF NOT EXISTS photos (
    id        INTEGER PRIMARY KEY,
    path      TEXT NOT NULL UNIQUE,
    taken_at  TEXT,
    ratio     REAL
);

CREATE TABLE IF NOT EXISTS index_stats (
    tokens     INTEGER,
    device     TEXT,     -- "cuda", "mps" o "cpu": la velocidad de la GPU no vale para otro ordenador sin ella
    per_second REAL,
    PRIMARY KEY (tokens, device)
);
"""


def vectors_table(tokens: int) -> str:
    """vectors_70, vectors_280…: una tabla de vectores por número de tokens."""
    if tokens not in TOKEN_OPTIONS:  # el nombre de la tabla nunca sale de fuera del código
        raise ValueError(f"El modelo no admite {tokens} tokens por imagen")
    return f"vectors_{tokens}"


def ensure_vectors(db: sqlite3.Connection, tokens: int) -> None:
    db.execute(
        f"""
        CREATE VIRTUAL TABLE IF NOT EXISTS {vectors_table(tokens)} USING vec0(
            photo_id  INTEGER PRIMARY KEY,
            embedding FLOAT[{DIMS}] distance_metric=cosine
        )
        """
    )


def connect(path: Path | str) -> sqlite3.Connection:
    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.enable_load_extension(True)
    sqlite_vec.load(db)  # añade a SQLite los tipos y funciones de vectores
    db.enable_load_extension(False)
    db.executescript(SCHEMA)
    if "ratio" not in [column["name"] for column in db.execute("PRAGMA table_info(photos)")]:
        db.execute("ALTER TABLE photos ADD COLUMN ratio REAL")  # las bases de datos de antes no la tienen
    if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'photo_vectors'").fetchone():
        ensure_vectors(db, OLD_TOKENS)  # los vectores de antes pasan a su tabla, sin volver a calcularlos
        db.execute(f"INSERT INTO {vectors_table(OLD_TOKENS)} (photo_id, embedding) SELECT photo_id, embedding FROM photo_vectors")
        db.execute("DROP TABLE photo_vectors")
        db.commit()
        db.execute("VACUUM")  # devuelve al disco el espacio de la tabla borrada
    return db


def drop_vectors(db: sqlite3.Connection, tokens: int) -> None:
    """Borra el índice entero de esos tokens. Su velocidad se queda: sirve para calcular cuánto tardaría."""
    db.execute(f"DROP TABLE IF EXISTS {vectors_table(tokens)}")
    db.commit()


def computed_tokens(db: sqlite3.Connection) -> list[int]:
    """Los números de tokens que ya tienen su tabla de vectores."""
    tables = {row["name"] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    return [tokens for tokens in TOKEN_OPTIONS if vectors_table(tokens) in tables]


def add_photo(db: sqlite3.Connection, path: str, taken_at: str | None, ratio: float | None = None) -> int:
    cursor = db.execute("INSERT INTO photos (path, taken_at, ratio) VALUES (?, ?, ?)", (path, taken_at, ratio))
    return cursor.lastrowid


def add_vector(db: sqlite3.Connection, tokens: int, photo_id: int, vector: np.ndarray) -> None:
    db.execute(
        f"INSERT INTO {vectors_table(tokens)} (photo_id, embedding) VALUES (?, ?)",
        (photo_id, vector.astype(np.float32)),
    )


def delete_photo(db: sqlite3.Connection, photo_id: int) -> None:
    for tokens in computed_tokens(db):  # de todos los índices a la vez
        db.execute(f"DELETE FROM {vectors_table(tokens)} WHERE photo_id = ?", (photo_id,))
    db.execute("DELETE FROM photos WHERE id = ?", (photo_id,))


def missing_vectors(db: sqlite3.Connection, tokens: int) -> list[sqlite3.Row]:
    """Las fotos que aún no tienen vector con estos tokens (todas, si la tabla no existe)."""
    if tokens not in computed_tokens(db):
        return db.execute("SELECT id, path FROM photos ORDER BY id").fetchall()
    return db.execute(
        f"SELECT id, path FROM photos WHERE id NOT IN (SELECT photo_id FROM {vectors_table(tokens)}) ORDER BY id"
    ).fetchall()


def set_speed(db: sqlite3.Connection, tokens: int, device: str, per_second: float) -> None:
    db.execute("INSERT OR REPLACE INTO index_stats (tokens, device, per_second) VALUES (?, ?, ?)", (tokens, device, per_second))


def token_stats(db: sqlite3.Connection, device: str) -> list[dict]:
    """Para cada número de tokens: si está calculado, cuántas fotos tiene y a qué velocidad se calculó en este dispositivo."""
    computed = computed_tokens(db)
    rows = db.execute("SELECT tokens, per_second FROM index_stats WHERE device = ?", (device,))
    speeds = {row["tokens"]: row["per_second"] for row in rows}
    return [
        {
            "tokens": tokens,
            "computed": tokens in computed,
            "photos": db.execute(f"SELECT COUNT(*) FROM {vectors_table(tokens)}").fetchone()[0] if tokens in computed else 0,
            "per_second": speeds.get(tokens),
        }
        for tokens in TOKEN_OPTIONS
    ]


def search(
    db: sqlite3.Connection, vector: np.ndarray, k: int = 30, exclude: int | None = None, tokens: int = VISION_TOKENS
) -> list[dict]:
    """Las k fotos más cercanas al vector en el índice de esos tokens. Distancia coseno: 0 es idéntico."""
    if tokens not in computed_tokens(db):
        return []  # ese índice aún no se ha calculado
    rows = db.execute(
        f"""
        WITH nearest AS (
            SELECT photo_id, distance
            FROM {vectors_table(tokens)}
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


def get_vector(db: sqlite3.Connection, photo_id: int, tokens: int = VISION_TOKENS) -> np.ndarray | None:
    if tokens not in computed_tokens(db):
        return None
    row = db.execute(f"SELECT embedding FROM {vectors_table(tokens)} WHERE photo_id = ?", (photo_id,)).fetchone()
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
    ensure_vectors(db, 70)
    for path, vector in zip(paths, vectors):
        add_vector(db, 70, add_photo(db, path, None, ratio=4 / 3), vector)

    query = vectors[1] + 0.01 * rng.normal(size=DIMS)  # casi igual que la foto 1
    for result in search(db, query / np.linalg.norm(query), k=3, tokens=70):
        print(f"  {result['score']:.3f}  {result['path']}  (proporción {result['ratio']:.2f})")
    print("sin calcular con 280:", len(missing_vectors(db, 280)), "fotos;", [s["photos"] for s in token_stats(db, "cpu")])

    print(json.dumps(folder_tree(db, "fotos"), indent=2, ensure_ascii=False))  # el árbol de carpetas
    print([photo["path"] for photo in folder_photos(db, "fotos/viajes")])  # sin las de viajes/2024
