"""Paso 1 · La conexión con el modelo.

EmbeddingGemma 2 se ejecuta en tu máquina. La primera vez se descarga de Hugging Face
(unos 1,5 GB) y a partir de ahí funciona sin conexión. El ejecutable de Windows lo lleva dentro.
"""

import os

import numpy as np
import torch
from PIL import Image
from sentence_transformers import SentenceTransformer

MODEL_ID = "google/embeddinggemma-2"
MODEL_REVISION = "f9972ac22e696a105c482202646979e33e4b5a1e"  # fijada: otra versión daría vectores que no casan con los guardados
MODEL_DIR = os.environ.get("PHOTOSEARCH_MODEL")  # una carpeta con el modelo ya descargado (la del ejecutable)

# Matryoshka: el vector se puede recortar a 512, 256 o 128 dimensiones.
# Ocupa menos, pero texto e imágenes tienen que usar siempre el mismo tamaño.
DIMS = 768

# Tokens por imagen: más tokens, más resolución y más detalle, pero más lento.
# El modelo solo admite estos cinco; 280 es su valor por defecto. La web deja elegir.
TOKEN_OPTIONS = (70, 140, 280, 560, 1120)
VISION_TOKENS = 70  # el de partida: unas 4 veces más rápido que 280 y, para fotos, casi igual

# En la GPU, con muchos tokens, lotes más pequeños: van igual de rápido y gastan mucha menos memoria.
# En el procesador, de una en una: va igual o algo más rápido (medido), y así se puede parar antes.
BATCH_SIZES = {70: 16, 140: 16, 280: 8, 560: 4, 1120: 4}


def pick_device() -> tuple[str, torch.dtype]:
    """GPU si la hay. bfloat16 donde está soportado; float16 nunca (el modelo no lo tolera)."""
    if torch.cuda.is_available():
        return "cuda", torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float32
    if torch.backends.mps.is_available():  # Mac con Apple Silicon
        return "mps", torch.bfloat16
    return "cpu", torch.float32


class Embedder:
    def __init__(self) -> None:
        device, dtype = pick_device()
        self.device = device  # la web lo enseña: sin GPU, calcular un índice va unas 65 veces más lento
        self.device_name = torch.cuda.get_device_name() if device == "cuda" else None
        self.model = SentenceTransformer(
            MODEL_DIR or MODEL_ID,
            revision=None if MODEL_DIR else MODEL_REVISION,  # una carpeta no tiene versiones
            device=device,
            # Solo texto e imagen: sin el encoder de audio son 440M parámetros en vez de 740M
            config_kwargs={"audio_config": None},
            model_kwargs={"dtype": dtype},
        )

    def batch_size(self, tokens: int) -> int:
        return 1 if self.device == "cpu" else BATCH_SIZES[tokens]

    def embed_images(self, images: list[Image.Image], tokens: int = VISION_TOKENS) -> np.ndarray:
        """Una fila de DIMS números por imagen. Las imágenes van sin prefijo."""
        return self.model.encode(
            images,
            batch_size=self.batch_size(tokens),
            truncate_dim=DIMS,
            normalize_embeddings=True,  # vuelve a normalizar después de recortar
            processing_kwargs={"image": {"max_soft_tokens": tokens}},  # se elige en cada llamada, sin recargar el modelo
        )

    def embed_query(self, text: str) -> np.ndarray:
        """El texto de búsqueda lleva el prefijo 'task: search result | query: '."""
        return self.model.encode(
            text,
            prompt_name="SearchQuery",
            truncate_dim=DIMS,
            normalize_embeddings=True,
        )
