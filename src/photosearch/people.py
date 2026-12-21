"""Paso 7 · Las personas: agrupar caras, ponerles nombre, reconocerlas en las demás fotos y avisar de las dudas.

Solo se compara con las caras confirmadas por el usuario, nunca con las que puso el programa: así un
error no arrastra a otros. Y lo que el usuario ha puesto a mano no se cambia jamás: como mucho, se avisa.
"""

import json
import sqlite3

import numpy as np

# Medido con caras etiquetadas a mano (ver el manual, Conceptos, §15)
SURE = 0.40  # a partir de aquí se pone el nombre solo: una confusión de cada cien
MAYBE = 0.35  # entre este y SURE, se pregunta
MARGIN = 0.05  # si la segunda persona queda más cerca que esto, también se pregunta
LATER, DISCARDED = 1, 2  # valores de faces.hidden: apartada para más adelante y descartada
GROUP_DISTANCE = 0.40  # caras a menos de esta distancia van al mismo grupo; con 0,50 ya se mezclan personas


def load_faces(db: sqlite3.Connection) -> tuple[list[sqlite3.Row], np.ndarray]:
    """Todas las caras y una matriz con sus vectores, una fila por cara."""
    faces = db.execute("SELECT * FROM faces ORDER BY id").fetchall()
    stored = dict(db.execute("SELECT face_id, embedding FROM face_vectors").fetchall())
    return faces, np.array([np.frombuffer(stored[face["id"]], np.float32) for face in faces])


def center(vectors: np.ndarray) -> np.ndarray:
    mean = vectors.mean(axis=0)
    return mean / np.linalg.norm(mean)


def similarity(vectors: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Parecido con una persona: la media entre su cara más parecida y su «cara media».

    Solo con la más parecida, cuantas más caras confirmadas, más fácil es parecerse a alguna por casualidad.
    """
    return ((vectors @ known.T).max(axis=1) + vectors @ center(known)) / 2


def confirmed(faces: list[sqlite3.Row]) -> dict[int, list[int]]:
    """Persona → posiciones de sus caras confirmadas."""
    known: dict[int, list[int]] = {}
    for i, face in enumerate(faces):
        if face["source"] == "user":
            known.setdefault(face["person_id"], []).append(i)
    return known


def guesses(db: sqlite3.Connection) -> list[dict]:
    """Para cada cara sin confirmar que se parece a alguien: a quién, cuánto y si es seguro. De más a menos parecida."""
    faces, vectors = load_faces(db)
    known = confirmed(faces)
    open_faces = [i for i, face in enumerate(faces) if face["source"] != "user" and face["hidden"] != DISCARDED]
    if not known or not open_faces:
        return []
    people = list(known)
    scores = np.column_stack([similarity(vectors[open_faces], vectors[known[person]]) for person in people])
    column = {person: j for j, person in enumerate(people)}
    row = {faces[i]["id"]: n for n, i in enumerate(open_faces)}
    for face_id, person in db.execute("SELECT face_id, person_id FROM face_rejections"):
        if face_id in row and person in column:
            scores[row[face_id], column[person]] = -1  # «no es Ana»: no se vuelve a proponer
    best = scores.argmax(axis=1)
    top = scores.max(axis=1)
    second = np.partition(scores, -2, axis=1)[:, -2] if len(people) > 1 else np.full(len(top), -1.0)

    taken = {(faces[i]["photo_id"], person) for person, positions in known.items() for i in positions}
    found = []
    for n in np.argsort(-top):
        if top[n] < MAYBE:
            break  # van de más a menos parecida: las siguientes tampoco llegan
        face, person = faces[open_faces[n]], people[best[n]]
        if (face["photo_id"], person) in taken:
            continue  # nadie sale dos veces en la misma foto: se queda con la cara más parecida
        sure = bool(top[n] >= SURE and top[n] - second[n] >= MARGIN)
        if sure:
            taken.add((face["photo_id"], person))
        found.append({**brief(face), "person_id": person, "score": round(float(top[n]), 3), "sure": sure, "hidden": bool(face["hidden"])})
    return found


def recognize(db: sqlite3.Connection) -> int:
    """Vuelve a poner, desde cero, los nombres que pone el programa. Los del usuario no se tocan."""
    sure = [guess for guess in guesses(db) if guess["sure"]]
    db.execute("UPDATE faces SET person_id = NULL, source = NULL WHERE source = 'auto'")
    db.executemany(
        "UPDATE faces SET person_id = ?, source = 'auto' WHERE id = ? AND source IS NULL",
        [(guess["person_id"], guess["id"]) for guess in sure],
    )
    db.execute("DELETE FROM people WHERE id NOT IN (SELECT person_id FROM faces WHERE source = 'user')")  # ya no le queda ninguna cara
    db.execute("DELETE FROM face_rejections WHERE person_id NOT IN (SELECT id FROM people)")
    return len(sure)


def questions(db: sqlite3.Connection) -> list[dict]:
    """Las caras por las que hay que preguntar: «¿Es Ana?». Por las apartadas para más adelante no se pregunta."""
    return [guess for guess in guesses(db) if not guess["sure"] and not guess["hidden"]]


def groups(db: sqlite3.Connection, hidden: int = 0) -> list[list[dict]]:
    """Caras sin nombre que parecen de la misma persona, empezando por quien más sale. Con `hidden`, las apartadas o las descartadas."""
    faces, vectors = load_faces(db)
    unnamed = [i for i, face in enumerate(faces) if face["person_id"] is None and face["hidden"] == hidden]
    if not unnamed:
        return []
    from sklearn.cluster import DBSCAN  # tarda en cargar

    # DBSCAN no pide cuántas personas hay: une las caras cercanas, y las que no tienen a nadie cerca se quedan fuera (-1)
    # Entre las apartadas y las descartadas, también salen las sueltas: si no, no habría forma de recuperarlas
    labels = DBSCAN(eps=GROUP_DISTANCE, min_samples=1 if hidden else 2, metric="cosine").fit_predict(vectors[unnamed])
    together: dict[int, list[int]] = {}
    for i, label in zip(unnamed, labels):
        if label >= 0:
            together.setdefault(label, []).append(i)
    found = []
    for members in together.values():
        typical = vectors[members] @ center(vectors[members])
        found.append([brief(faces[members[n]]) for n in np.argsort(-typical)])  # las más típicas, delante
    # Primero los grupos con más caras grandes: las de 30 píxeles suelen ser gente del fondo
    return sorted(found, key=lambda group: (sum(face["size"] >= 60 for face in group), len(group)), reverse=True)


def doubts(db: sqlite3.Connection) -> list[dict]:
    """Nombres que parecen equivocados. Solo avisa: decide quien conoce a las personas."""
    faces, vectors = load_faces(db)
    known = confirmed(faces)
    found = []
    seen: dict[tuple[int, int], int] = {}
    for face in faces:
        if face["person_id"] is not None:
            key = (face["photo_id"], face["person_id"])
            seen[key] = seen.get(key, 0) + 1
    scores = {person: similarity(vectors, vectors[positions]) for person, positions in known.items()}
    for i, face in enumerate(faces):
        if face["reviewed"]:  # ya se miró y estaba bien
            continue
        person, reason, other = face["person_id"], None, None
        if person is not None and seen[face["photo_id"], person] > 1:
            reason = "repeated"
        elif face["source"] == "user":
            rivals = {p: s[i] for p, s in scores.items() if p != person}
            rival = max(rivals, key=rivals.get, default=None)
            if rival is not None and rivals[rival] >= SURE:
                rest = [j for j in known.get(person, []) if j != i]  # sin ella misma, que siempre se parece un 100 %
                own = float(similarity(vectors[[i]], vectors[rest])[0]) if rest else MAYBE
                if rivals[rival] > own + MARGIN:
                    reason, other = "other", rival
        if reason:
            found.append({**brief(face), "person_id": person, "reason": reason, "other_id": other})
    return sorted(found, key=lambda doubt: (doubt["reason"], doubt["photo_id"]))  # «other» va antes que «repeated»


def brief(face: sqlite3.Row) -> dict:
    """Lo que necesita la web para enseñar una cara."""
    return {key: face[key] for key in ("id", "photo_id", "x", "y", "w", "h", "size")}


def find_person(db: sqlite3.Connection, name: str) -> int | None:
    for row in db.execute("SELECT id, name FROM people"):  # en Python: SQLite no sabe que «Á» y «á» son la misma letra
        if row["name"].casefold() == name.casefold():
            return row["id"]
    return None


def clean_name(name: str) -> str:
    name = " ".join(name.split())
    if not 1 <= len(name) <= 60:
        raise ValueError("El nombre tiene que tener entre 1 y 60 letras")
    return name


def name_faces(db: sqlite3.Connection, face_ids: list[int], name: str, not_ids: list[int] = []) -> int:
    """Pone nombre a unas caras. Las de `not_ids` estaban en el grupo, pero el usuario ha dicho que no son esa persona."""
    name = clean_name(name)
    person = find_person(db, name)
    if person is None:
        person = db.execute("INSERT INTO people (name) VALUES (?)", (name,)).lastrowid
    for face_id in face_ids:
        db.execute("UPDATE faces SET person_id = ?, source = 'user', hidden = 0, reviewed = 0 WHERE id = ?", (person, face_id))
        db.execute("DELETE FROM face_rejections WHERE face_id = ? AND person_id = ?", (face_id, person))
    reject(db, not_ids, person)
    return person


def reject(db: sqlite3.Connection, face_ids: list[int], person: int) -> None:
    """«No es Ana»: se le quita el nombre, si lo tenía, y no se vuelve a proponer."""
    for face_id in face_ids:
        db.execute("INSERT OR IGNORE INTO face_rejections (face_id, person_id) VALUES (?, ?)", (face_id, person))
        db.execute("UPDATE faces SET person_id = NULL, source = NULL, reviewed = 0 WHERE id = ? AND person_id = ?", (face_id, person))
    recognize(db)


def hide(db: sqlite3.Connection, face_ids: list[int]) -> None:
    """«Más adelante»: se apartan de «¿Quién es?». Si luego se reconoce a esa persona, reciben su nombre como las demás."""
    for face_id in face_ids:
        db.execute("UPDATE faces SET person_id = NULL, source = NULL, hidden = ?, reviewed = 0 WHERE id = ?", (LATER, face_id))
    recognize(db)


def discard(db: sqlite3.Connection, face_ids: list[int]) -> None:
    """«Descartar»: desconocidos, carteles, estatuas… Ni salen en las listas ni se les pone nombre solos."""
    for face_id in face_ids:
        db.execute("UPDATE faces SET person_id = NULL, source = NULL, hidden = ?, reviewed = 0 WHERE id = ?", (DISCARDED, face_id))
    recognize(db)


def restore(db: sqlite3.Connection, face_ids: list[int]) -> None:
    """Deshace «Más adelante» o «Descartar»: las caras vuelven a salir al poner nombres."""
    for face_id in face_ids:
        db.execute("UPDATE faces SET hidden = 0 WHERE id = ?", (face_id,))
    recognize(db)


def accept(db: sqlite3.Connection, face_ids: list[int]) -> None:
    """«Está bien»: la duda no vuelve a salir, y un nombre puesto por el programa queda confirmado."""
    for face_id in face_ids:
        db.execute("UPDATE faces SET reviewed = 1, source = CASE WHEN person_id IS NULL THEN NULL ELSE 'user' END WHERE id = ?", (face_id,))
    recognize(db)


def rename(db: sqlite3.Connection, person: int, name: str, merge: bool = False) -> int:
    """Cambia el nombre. Si ya lo tiene otra persona, con `merge` se juntan las dos. Devuelve con cuál se queda."""
    name = clean_name(name)
    other = find_person(db, name)
    if other is None or other == person:
        db.execute("UPDATE people SET name = ? WHERE id = ?", (name, person))
        return person
    if not merge:
        raise FileExistsError(f"Ya hay una persona que se llama {name}")
    db.execute("UPDATE faces SET person_id = ? WHERE person_id = ?", (other, person))
    db.execute("UPDATE OR REPLACE face_rejections SET person_id = ? WHERE person_id = ?", (other, person))
    recognize(db)
    return other


def forget(db: sqlite3.Connection, person: int) -> None:
    """Quita la persona: sus caras vuelven a estar sin nombre."""
    db.execute("UPDATE faces SET person_id = NULL, source = NULL, reviewed = 0 WHERE person_id = ?", (person,))
    recognize(db)


def count_discarded(db: sqlite3.Connection) -> int:
    return db.execute("SELECT COUNT(*) FROM faces WHERE hidden = ?", (DISCARDED,)).fetchone()[0]


def list_people(db: sqlite3.Connection) -> list[dict]:
    rows = db.execute(
        """
        SELECT people.id, people.name, COUNT(DISTINCT photo_id) AS photos,
               (SELECT id FROM faces WHERE person_id = people.id ORDER BY source = 'user' DESC, size DESC LIMIT 1) AS cover
        FROM people JOIN faces ON faces.person_id = people.id
        GROUP BY people.id
        """
    ).fetchall()
    return sorted((dict(row) for row in rows), key=lambda person: person["name"].casefold())


def photos_with(db: sqlite3.Connection, together: list[int]) -> list[int]:
    """Los id de las fotos en las que salen todas estas personas a la vez."""
    rows = db.execute(
        """
        SELECT photo_id FROM faces WHERE person_id IN (SELECT value FROM json_each(?))
        GROUP BY photo_id HAVING COUNT(DISTINCT person_id) = ?
        """,
        (json.dumps(together), len(set(together))),
    ).fetchall()
    return [row["photo_id"] for row in rows]


def person_photos(db: sqlite3.Connection, together: list[int]) -> list[dict]:
    """Esas mismas fotos, por fecha, para la rejilla."""
    rows = db.execute(
        """
        SELECT id, path, taken_at, ratio FROM photos WHERE id IN (SELECT value FROM json_each(?))
        ORDER BY taken_at IS NULL, taken_at DESC, id DESC
        """,
        (json.dumps(photos_with(db, together)),),
    ).fetchall()
    return [dict(row) for row in rows]


def companions(db: sqlite3.Connection, together: list[int]) -> list[dict]:
    """Quién más sale en esas fotos, y en cuántas: así la web solo ofrece combinaciones que existen."""
    rows = db.execute(
        """
        SELECT people.id, people.name, COUNT(DISTINCT photo_id) AS photos
        FROM faces JOIN people ON people.id = person_id
        WHERE photo_id IN (SELECT value FROM json_each(?)) AND person_id NOT IN (SELECT value FROM json_each(?))
        GROUP BY people.id
        """,
        (json.dumps(photos_with(db, together)), json.dumps(together)),
    ).fetchall()
    return sorted((dict(row) for row in rows), key=lambda person: person["name"].casefold())


def photo_faces(db: sqlite3.Connection, photo_id: int) -> list[dict]:
    rows = db.execute(
        """
        SELECT faces.id, photo_id, x, y, w, h, size, person_id, source, hidden, name
        FROM faces LEFT JOIN people ON people.id = person_id WHERE photo_id = ? ORDER BY x
        """,
        (photo_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def faces_beside(db: sqlite3.Connection, face_id: int) -> list[sqlite3.Row]:
    """Las caras de la misma foto que esta (ella incluida), con la ruta de la foto."""
    return db.execute(
        """
        SELECT faces.id, x, y, w, h, path FROM faces JOIN photos ON photos.id = photo_id
        WHERE photo_id = (SELECT photo_id FROM faces WHERE id = ?)
        """,
        (face_id,),
    ).fetchall()


if __name__ == "__main__":
    from . import db as store

    # Prueba sin modelos: tres personas inventadas, cada una con 12 caras alrededor de un vector al azar, y 10 desconocidos
    db = store.connect(":memory:")
    rng = np.random.default_rng(0)
    unit = lambda vector: vector / np.linalg.norm(vector)
    real: dict[int, int] = {}  # cara → persona de verdad (-1, desconocido)
    bases = [unit(rng.normal(size=store.FACE_DIMS)) for _ in range(3)]
    for who in [n % 3 for n in range(36)] + [-1] * 10:
        base = bases[who] if who >= 0 else unit(rng.normal(size=store.FACE_DIMS))
        vector = unit(base + 0.7 * unit(rng.normal(size=store.FACE_DIMS)))
        photo = store.add_photo(db, f"fotos/{len(real)}.jpg", None)
        store.save_faces(db, photo, [{"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2, "score": 0.9, "size": 100.0, "vector": vector}], "prueba")
        real[len(real) + 1] = who

    found = groups(db)
    print("grupos:", [len(group) for group in found], "· mezclados:", sum(len({real[f["id"]] for f in group}) > 1 for group in found))
    for group, name in zip(found, ("Ana", "Luis", "Eva")):
        name_faces(db, [face["id"] for face in group[:5]], name)  # solo cinco caras de cada uno: las demás, el programa
    print([(person["name"], person["photos"]) for person in list_people(db)], "· preguntas:", len(questions(db)))
    luis = find_person(db, "luis")
    wrong = next(face["id"] for face in found[0] if face["id"] not in [f["id"] for f in found[0][:5]])
    name_faces(db, [wrong], "Luis")  # una cara de Ana con el nombre de Luis
    print("dudas:", [(doubt["id"] == wrong, doubt["reason"]) for doubt in doubts(db)])
    reject(db, [wrong], luis)
    print("tras corregirla:", len(doubts(db)), "dudas ·", [(person["name"], person["photos"]) for person in list_people(db)])
