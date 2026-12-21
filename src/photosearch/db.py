"""Paso 2 · La base de datos: SQLite + sqlite-vec.

Una tabla normal con los datos de cada foto y una tabla virtual (vec0) con sus vectores
por cada número de tokens que se haya calculado. Las caras, igual: una tabla con sus recuadros
y otra con sus vectores. Todo vive en un único archivo, sin servidor.
"""

import json
import sqlite3
from pathlib import Path

import numpy as np
import sqlite_vec

from .embedder import DIMS, TOKEN_OPTIONS, VISION_TOKENS

FACE_DIMS = 512  # los números del vector de una cara (AuraFace)
MAX_K = 4096  # sqlite-vec no devuelve más vecinos en una consulta
OLD_TOKENS = 70  # la tabla photo_vectors de antes siempre se calculó con 70 tokens

NEW_COLUMNS = (  # columnas que no estaban en la primera versión de su tabla
    ("photos", "ratio", "REAL"),
    ("photos", "fingerprint", "TEXT"),
    ("faces", "hidden", "INTEGER NOT NULL DEFAULT 0"),
    ("faces", "reviewed", "INTEGER NOT NULL DEFAULT 0"),
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS photos (
    id        INTEGER PRIMARY KEY,
    path      TEXT NOT NULL UNIQUE,
    taken_at  TEXT,
    ratio     REAL,
    fingerprint TEXT     -- huella del contenido: reconoce la foto aunque cambie de carpeta o de nombre
);

CREATE TABLE IF NOT EXISTS index_stats (
    tokens     INTEGER,
    device     TEXT,     -- "cuda", "mps" o "cpu": la velocidad de la GPU no vale para otro ordenador sin ella
    per_second REAL,
    PRIMARY KEY (tokens, device)
);

CREATE TABLE IF NOT EXISTS people (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE IF NOT EXISTS faces (
    id        INTEGER PRIMARY KEY,
    photo_id  INTEGER NOT NULL,
    x REAL, y REAL, w REAL, h REAL,   -- el recuadro, en proporción: vale para la foto y para su miniatura
    score     REAL,                   -- confianza de que es una cara
    size      REAL,                   -- píxeles: de una cara grande se reconoce mejor a la persona
    person_id INTEGER,
    source    TEXT CHECK (source IN ('user', 'auto')),  -- quién puso el nombre
    hidden    INTEGER NOT NULL DEFAULT 0,  -- 1, «Más adelante»; 2, descartada: ver people.py
    reviewed  INTEGER NOT NULL DEFAULT 0   -- «Está bien»: esta duda ya se ha mirado
);
CREATE INDEX IF NOT EXISTS faces_photo ON faces (photo_id);
CREATE INDEX IF NOT EXISTS faces_person ON faces (person_id);

CREATE TABLE IF NOT EXISTS face_vectors (  -- una tabla normal: se leen todos a la vez, no se buscan vecinos
    face_id   INTEGER PRIMARY KEY,
    embedding BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS face_rejections (  -- «no es Ana»: para no volver a proponerlo
    face_id   INTEGER,
    person_id INTEGER,
    PRIMARY KEY (face_id, person_id)
);

CREATE TABLE IF NOT EXISTS face_scans (  -- fotos ya miradas, tengan caras o no, y con qué modelos
    photo_id INTEGER PRIMARY KEY,
    model    TEXT NOT NULL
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
    for table, name, kind in NEW_COLUMNS:
        if name not in [column["name"] for column in db.execute(f"PRAGMA table_info({table})")]:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")  # las bases de datos de antes no la tienen
    if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'face_vectors' AND sql LIKE 'CREATE VIRTUAL%'").fetchone():
        db.execute("BEGIN")  # todo o nada: si se corta a mitad, la tabla de antes sigue ahí
        db.execute("CREATE TEMP TABLE copy AS SELECT face_id, embedding FROM face_vectors")  # al principio era vec0: 50 veces más lenta de leer
        db.execute("DROP TABLE face_vectors")
        db.execute("CREATE TABLE face_vectors (face_id INTEGER PRIMARY KEY, embedding BLOB NOT NULL)")
        db.execute("INSERT INTO face_vectors SELECT face_id, embedding FROM temp.copy")
        db.execute("DROP TABLE temp.copy")
        db.commit()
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


def add_photo(
    db: sqlite3.Connection, path: str, taken_at: str | None, ratio: float | None = None, fingerprint: str | None = None
) -> int:
    cursor = db.execute(
        "INSERT INTO photos (path, taken_at, ratio, fingerprint) VALUES (?, ?, ?, ?)", (path, taken_at, ratio, fingerprint)
    )
    return cursor.lastrowid


def add_vector(db: sqlite3.Connection, tokens: int, photo_id: int, vector: np.ndarray) -> None:
    db.execute(
        f"INSERT INTO {vectors_table(tokens)} (photo_id, embedding) VALUES (?, ?)",
        (photo_id, vector.astype(np.float32)),
    )


def delete_photo(db: sqlite3.Connection, photo_id: int) -> None:
    for tokens in computed_tokens(db):  # de todos los índices a la vez
        db.execute(f"DELETE FROM {vectors_table(tokens)} WHERE photo_id = ?", (photo_id,))
    delete_faces(db, photo_id)
    db.execute("DELETE FROM photos WHERE id = ?", (photo_id,))


def delete_faces(db: sqlite3.Connection, photo_id: int) -> None:
    """Las caras de una foto, con sus vectores y sus «no es Ana». Las personas se quedan."""
    for (face_id,) in db.execute("SELECT id FROM faces WHERE photo_id = ?", (photo_id,)).fetchall():
        db.execute("DELETE FROM face_vectors WHERE face_id = ?", (face_id,))
        db.execute("DELETE FROM face_rejections WHERE face_id = ?", (face_id,))
    db.execute("DELETE FROM faces WHERE photo_id = ?", (photo_id,))
    db.execute("DELETE FROM face_scans WHERE photo_id = ?", (photo_id,))


def save_faces(db: sqlite3.Connection, photo_id: int, faces: list[dict], model: str) -> list[int]:
    """Guarda las caras de una foto y apunta que ya está mirada, aunque no tenga ninguna. Devuelve sus id."""
    delete_faces(db, photo_id)  # si se miró con otros modelos, sus caras ya no valen
    ids = []
    for face in faces:
        cursor = db.execute(
            "INSERT INTO faces (photo_id, x, y, w, h, score, size) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (photo_id, *(face[key] for key in ("x", "y", "w", "h", "score", "size"))),
        )
        db.execute(
            "INSERT INTO face_vectors (face_id, embedding) VALUES (?, ?)", (cursor.lastrowid, face["vector"].astype(np.float32))
        )
        ids.append(cursor.lastrowid)
    db.execute("INSERT INTO face_scans (photo_id, model) VALUES (?, ?)", (photo_id, model))
    return ids


def face_ids(db: sqlite3.Connection, photo_id: int) -> list[int]:
    return [row["id"] for row in db.execute("SELECT id FROM faces WHERE photo_id = ?", (photo_id,))]


def missing_faces(db: sqlite3.Connection, model: str) -> list[sqlite3.Row]:
    """Las fotos en las que aún no se han buscado caras con estos modelos."""
    return db.execute(
        "SELECT id, path FROM photos WHERE id NOT IN (SELECT photo_id FROM face_scans WHERE model = ?) ORDER BY id", (model,)
    ).fetchall()


def count_faces(db: sqlite3.Connection) -> int:
    return db.execute("SELECT COUNT(*) FROM faces").fetchone()[0]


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
    db: sqlite3.Connection, vector: np.ndarray, k: int = 30, exclude: int | None = None, tokens: int = VISION_TOKENS,
    among: list[int] | None = None,
) -> list[dict]:
    """Las k fotos más cercanas al vector en el índice de esos tokens. Distancia coseno: 0 es idéntico.

    Con `among`, solo compite esa lista de fotos (las de una persona, por ejemplo).
    """
    if tokens not in computed_tokens(db):
        return []  # ese índice aún no se ha calculado
    # Se filtra dentro de la búsqueda, no después: entre las k más cercanas de todo el álbum podría no haber ninguna de la lista
    only = "AND photo_id IN (SELECT value FROM json_each(?))" if among is not None else ""
    values = [vector.astype(np.float32), min(k + 1, MAX_K)]  # +1 por si hay que quitar la propia foto
    if among is not None:
        values.append(json.dumps(among))  # una lista de cualquier longitud en un solo «?»
    rows = db.execute(
        f"""
        WITH nearest AS (
            SELECT photo_id, distance
            FROM {vectors_table(tokens)}
            WHERE embedding MATCH ? AND k = ? {only}
        )
        SELECT photos.id, photos.path, photos.taken_at, photos.ratio, nearest.distance
        FROM nearest
        JOIN photos ON photos.id = nearest.photo_id
        ORDER BY nearest.distance
        """,
        values,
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


def missing_fingerprints(db: sqlite3.Connection) -> list[sqlite3.Row]:
    return db.execute("SELECT id, path FROM photos WHERE fingerprint IS NULL").fetchall()


def set_fingerprint(db: sqlite3.Connection, photo_id: int, fingerprint: str) -> None:
    db.execute("UPDATE photos SET fingerprint = ? WHERE id = ?", (fingerprint, photo_id))


def set_path(db: sqlite3.Connection, photo_id: int, path: str) -> None:
    db.execute("UPDATE photos SET path = ? WHERE id = ?", (path, photo_id))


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

    face = {"x": 0.4, "y": 0.2, "w": 0.1, "h": 0.2, "score": 0.9, "size": 120.0, "vector": rng.normal(size=FACE_DIMS)}
    save_faces(db, 1, [face, face], "prueba")  # dos caras en la foto 1; se borran con ella
    print("caras:", count_faces(db), "· fotos sin mirar:", len(missing_faces(db, "prueba")), end=" · ")
    delete_photo(db, 1)
    print("al borrar la foto:", count_faces(db))

    print(json.dumps(folder_tree(db, "fotos"), indent=2, ensure_ascii=False))  # el árbol de carpetas
    print([photo["path"] for photo in folder_photos(db, "fotos/viajes")])  # sin las de viajes/2024
