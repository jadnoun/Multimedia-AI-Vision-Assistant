
from functools import lru_cache
from io import BytesIO

import open_clip
import torch
from huggingface_hub import hf_hub_download
from PIL import Image


MODEL_NAME = "ViT-B-32"
MODEL_REPOSITORY = "laion/CLIP-ViT-B-32-laion2B-s34B-b79K"
MODEL_FILENAME = "open_clip_model.safetensors"
EMBEDDING_DIMENSIONS = 512
DEVICE = "cpu"


@lru_cache(maxsize=1)
def _load_model():
    """Load the locally cached CLIP model only when first needed."""

    model_path = hf_hub_download(
        repo_id=MODEL_REPOSITORY,
        filename=MODEL_FILENAME,
        local_files_only=True,
    )

    model, _, preprocess = open_clip.create_model_and_transforms(
        MODEL_NAME,
        pretrained=model_path,
        device=DEVICE,
    )

    model.eval()
    tokenizer = open_clip.get_tokenizer(MODEL_NAME)

    return model, preprocess, tokenizer


def _normalize_embedding(embedding):
    """Return a unit-length vector suitable for similarity search."""

    embedding = torch.nn.functional.normalize(
        embedding.float(),
        p=2,
        dim=-1,
    )

    values = embedding[0].cpu().tolist()

    if len(values) != EMBEDDING_DIMENSIONS:
        raise ValueError("Unexpected CLIP embedding dimensions")

    return values


def embed_text(text: str) -> list[float]:
    """Generate a 512-dimensional embedding from a text description."""

    if not text or not text.strip():
        raise ValueError("Text must not be empty")

    model, _, tokenizer = _load_model()

    tokens = tokenizer([text])

    with torch.inference_mode():
        embedding = model.encode_text(tokens)

    return _normalize_embedding(embedding)


def embed_image(image_bytes: bytes) -> list[float]:
    """Generate a 512-dimensional embedding from image bytes."""

    if not image_bytes:
        raise ValueError("Image must not be empty")

    model, preprocess, _ = _load_model()

    with Image.open(BytesIO(image_bytes)) as image:
        rgb_image = image.convert("RGB")
        image_tensor = preprocess(rgb_image).unsqueeze(0)

    with torch.inference_mode():
        embedding = model.encode_image(image_tensor)

    return _normalize_embedding(embedding)
