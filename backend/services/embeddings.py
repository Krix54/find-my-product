"""Multimodal embedding providers: CLIP (512-d) for images and Sentence-Embeddings (384-d) for text."""

from __future__ import annotations

import hashlib
import io
import math
import re
from functools import lru_cache
from typing import Sequence

import numpy as np
from PIL import Image

from backend.config import settings

CLIP_DIM = 512
TEXT_DIM = 384

# Canonical semantic synonym groups to boost recall in local deterministic fallback
_SYNONYM_MAP = {
    "backpack": "bag rucksack daypack pack",
    "bag": "backpack satchel tote handbag pack",
    "laptop": "macbook notebook computer ultrabook thinkpad",
    "macbook": "laptop apple computer notebook",
    "phone": "iphone smartphone mobile cellphone android galaxy pixel",
    "iphone": "phone smartphone apple mobile",
    "earbuds": "airpods earphones headphones buds wireless",
    "airpods": "earbuds headphones earphones apple wireless",
    "headphones": "headset earbuds earphones audio sony bose",
    "wallet": "billfold purse cardholder leather cash",
    "keys": "keychain fob lanyard key",
    "bottle": "flask tumbler hydroflask thermos waterbottle",
    "id_card": "student id badge card pass permit",
    "watch": "smartwatch timepiece applewatch garmin wristwatch",
    "glasses": "spectacles sunglasses eyewear frames",
    "charger": "adapter cable usbc powerbank brick",
}


def _l2_normalize(vec: np.ndarray) -> list[float]:
    norm = float(np.linalg.norm(vec))
    if norm <= 1e-12:
        out = np.zeros_like(vec, dtype=np.float32)
        out[0] = 1.0
        return out.tolist()
    return (vec / norm).astype(np.float32).tolist()


@lru_cache(maxsize=1)
def _load_open_clip():
    if settings.clip_provider != "open_clip":
        return None
    try:  # pragma: no cover - optional heavy dependency
        import open_clip
        import torch

        model, _, preprocess = open_clip.create_model_and_transforms("ViT-B-32", pretrained="laion2b_s34b_b79k")
        model.eval()
        return model, preprocess, torch
    except Exception:
        return None


@lru_cache(maxsize=1)
def _load_sentence_transformer():
    if settings.text_provider != "sentence_transformers":
        return None
    try:  # pragma: no cover - optional heavy dependency
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer("all-MiniLM-L6-v2")
    except Exception:
        return None


@lru_cache(maxsize=1)
def _clip_projection_matrix(in_dim: int) -> np.ndarray:
    rng = np.random.default_rng(seed=420512)
    return rng.normal(0.0, 1.0 / math.sqrt(in_dim), size=(in_dim, CLIP_DIM)).astype(np.float32)


def _local_clip_image_embedding(image_bytes: bytes) -> list[float]:
    """Deterministic 512-d visual descriptor (color histograms + spatial grid + edge gradients)."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB").resize((64, 64))
    arr = np.asarray(img, dtype=np.float32) / 255.0  # (64, 64, 3)

    features: list[float] = []
    # 1. Global RGB stats (48 dims)
    for c in range(3):
        hist, _ = np.histogram(arr[:, :, c], bins=16, range=(0.0, 1.0))
        features.extend((hist / (hist.sum() + 1e-6)).tolist())

    # 2. 4x4 spatial cell mean + std RGB (96 dims)
    for gy in range(4):
        for gx in range(4):
            patch = arr[gy * 16 : (gy + 1) * 16, gx * 16 : (gx + 1) * 16, :]
            features.extend(patch.mean(axis=(0, 1)).tolist())
            features.extend(patch.std(axis=(0, 1)).tolist())

    # 3. Horizontal & vertical luminance edge energy in 4x4 grid (32 dims)
    lum = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    dx = np.abs(np.diff(lum, axis=1, prepend=lum[:, :1]))
    dy = np.abs(np.diff(lum, axis=0, prepend=lum[:1, :]))
    for gy in range(4):
        for gx in range(4):
            features.append(float(dx[gy * 16 : (gy + 1) * 16, gx * 16 : (gx + 1) * 16].mean()))
            features.append(float(dy[gy * 16 : (gy + 1) * 16, gx * 16 : (gx + 1) * 16].mean()))

    raw = np.asarray(features, dtype=np.float32)  # 176 dims
    vec = raw @ _clip_projection_matrix(raw.size)
    return _l2_normalize(vec)


def _local_text_embedding(text: str) -> list[float]:
    """Deterministic 384-d semantic feature-hashed embedding with synonym expansion."""
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", (text or "").lower()).strip()
    tokens = [t for t in cleaned.split() if len(t) > 1]
    expanded: list[str] = []
    for tok in tokens:
        expanded.append(tok)
        if tok in _SYNONYM_MAP:
            expanded.extend(_SYNONYM_MAP[tok].split())

    vec = np.zeros(TEXT_DIM, dtype=np.float32)
    # Unigrams (weight 1.0)
    for tok in expanded:
        digest = hashlib.blake2b(f"u:{tok}".encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % TEXT_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * 1.0

    # Bigrams (weight 0.8)
    for a, b in zip(tokens, tokens[1:]):
        digest = hashlib.blake2b(f"b:{a}_{b}".encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % TEXT_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign * 0.8

    # Character trigrams (weight 0.35) for fuzzy spelling/brand resilience
    for tok in tokens:
        padded = f"^{tok}$"
        for i in range(max(0, len(padded) - 2)):
            tri = padded[i : i + 3]
            digest = hashlib.blake2b(f"c:{tri}".encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % TEXT_DIM
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * 0.35

    return _l2_normalize(vec)


def embed_image(image_bytes: bytes | None) -> list[float] | None:
    if not image_bytes:
        return None
    clip_bundle = _load_open_clip()
    if clip_bundle is not None:  # pragma: no cover
        model, preprocess, torch = clip_bundle
        image = preprocess(Image.open(io.BytesIO(image_bytes)).convert("RGB")).unsqueeze(0)
        with torch.no_grad():
            feats = model.encode_image(image)
            feats = feats / feats.norm(dim=-1, keepdim=True)
        return feats[0].cpu().numpy().astype(np.float32).tolist()
    return _local_clip_image_embedding(image_bytes)


def embed_text(text: str) -> list[float]:
    st_model = _load_sentence_transformer()
    if st_model is not None:  # pragma: no cover
        emb = st_model.encode(text, normalize_embeddings=True)
        return emb.astype(np.float32).tolist()
    return _local_text_embedding(text)


def build_item_embedding_text(
    description: str,
    category: str,
    colour: str,
    brand: str,
    marks: Sequence[str],
    location_name: str,
) -> str:
    parts = [category, colour, brand, description, " ".join(marks), location_name]
    return " | ".join(p.strip() for p in parts if p and p.strip())
