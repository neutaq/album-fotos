"""Paso 6 · Las caras: encontrarlas en una foto y convertir cada una en un vector.

Dos modelos pequeños, los dos en el procesador con OpenCV. YuNet (MIT) dice dónde hay caras y va
dentro del paquete. AuraFace (Apache 2.0) convierte cada cara en 512 números: dos fotos de la misma
persona dan vectores parecidos. Se descarga de Hugging Face la primera vez (260 MB).

Van en el procesador aunque haya tarjeta gráfica: el álbum es también para ordenadores familiares
que no la tienen, son bastante rápidos así y la tarjeta queda libre para Gemma.
"""

import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)  # solo errores: los avisos de OpenCV no le dicen nada a quien usa el álbum
YUNET = Path(__file__).parent / "models" / "face_detection_yunet_2026may.onnx"
AURAFACE_ID = "fal/AuraFace-v1"
AURAFACE_FILE = "glintr100.onnx"
AURAFACE_REVISION = "af6d057c9b0ec4071d4c49c80e3539258798b609"  # fijada, como la de Gemma
FACES_DIR = os.environ.get("PHOTOSEARCH_FACES")  # una carpeta con AuraFace ya descargado (la del ejecutable)

FACES_MODEL = "yunet-2026may+auraface-v1"  # se guarda con cada foto mirada: si cambia, hay que volver a mirarlas todas
PHOTO_SIDE = 1600  # a 1024 píxeles se escapa una de cada diez caras (medido)
MIN_SCORE = 0.7  # confianza de YuNet a partir de la cual es una cara
MIN_SIZE = 30  # píxeles: en una cara más pequeña no se distingue a nadie

# Dónde tienen que caer ojos, nariz y comisuras en el recorte de 112×112: así se entrenó AuraFace
CROP = 112
TEMPLATE = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]])


def alignment(points: np.ndarray) -> np.ndarray:
    """El giro, la escala y el desplazamiento que mejor llevan los 5 puntos de la cara a la plantilla."""
    x, y = points.T
    one, zero = np.ones(5), np.zeros(5)
    # u = a·x − b·y + tx ; v = b·x + a·y + ty : diez ecuaciones y cuatro incógnitas, por mínimos cuadrados
    system = np.vstack([np.column_stack([x, -y, one, zero]), np.column_stack([y, x, zero, one])])
    a, b, tx, ty = np.linalg.lstsq(system, TEMPLATE.T.ravel(), rcond=None)[0]
    return np.array([[a, -b, tx], [b, a, ty]])


def auraface_path() -> str:
    if FACES_DIR:
        return str(Path(FACES_DIR) / AURAFACE_FILE)
    from huggingface_hub import hf_hub_download

    return hf_hub_download(AURAFACE_ID, AURAFACE_FILE, revision=AURAFACE_REVISION)  # si ya está, no descarga nada


class FaceFinder:
    def __init__(self) -> None:
        # Se leen con Python y se pasan como bytes: en Windows, OpenCV no abre rutas con tildes o eñes
        self.detector = cv2.FaceDetectorYN.create("onnx", np.fromfile(YUNET, np.uint8), np.empty(0, np.uint8), (320, 320), MIN_SCORE)
        self.recognizer = cv2.dnn.readNetFromONNX(np.fromfile(auraface_path(), np.uint8))

    def find(self, image: Image.Image) -> list[dict]:
        """Las caras de la foto: recuadro en proporción (de 0 a 1), confianza, tamaño en píxeles y vector."""
        image = image.copy()
        image.thumbnail((PHOTO_SIDE, PHOTO_SIDE))
        pixels = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)  # OpenCV trabaja en azul, verde, rojo
        height, width = pixels.shape[:2]
        self.detector.setInputSize((width, height))
        _, found = self.detector.detect(pixels)
        faces = []
        for row in found if found is not None else []:  # 4 números del recuadro, 10 de los puntos y la confianza
            x, y, w, h = (float(value) for value in row[:4])
            if min(w, h) < MIN_SIZE:
                continue
            left, top = max(0.0, x), max(0.0, y)  # una cara cortada por el borde da un recuadro que se sale
            right, bottom = min(float(width), x + w), min(float(height), y + h)
            faces.append(
                {
                    "x": left / width, "y": top / height, "w": (right - left) / width, "h": (bottom - top) / height,
                    "score": float(row[14]), "size": min(w, h),
                    "vector": self.embed(pixels, row[4:14].reshape(5, 2)),
                }
            )
        return faces

    def embed(self, pixels: np.ndarray, points: np.ndarray) -> np.ndarray:
        crop = cv2.warpAffine(pixels, alignment(points), (CROP, CROP))  # la cara, derecha y centrada
        blob = cv2.dnn.blobFromImage(crop, 1 / 127.5, (CROP, CROP), (127.5,) * 3, swapRB=True)  # de 0…255 a −1…1, en RGB
        self.recognizer.setInput(blob)
        vector = self.recognizer.forward().ravel()
        return vector / np.linalg.norm(vector)  # de longitud 1, como los de Gemma


if __name__ == "__main__":
    import sys

    from .indexer import load_photo

    # Prueba: parecido entre todas las caras de las fotos que se pasen
    finder = FaceFinder()
    faces = [face for path in sys.argv[1:] for face in finder.find(load_photo(Path(path), 1120)[0])]
    print(f"{len(faces)} caras")
    if faces:
        vectors = np.array([face["vector"] for face in faces])
        print(np.round(vectors @ vectors.T, 2))
