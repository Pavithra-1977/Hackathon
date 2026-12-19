"""
Perceptual image hashing helper (pHash & dHash).
Uses `imagehash` when installed; falls back cleanly to an equivalent pure-NumPy + Pillow
64-bit 2D DCT pHash and gradient dHash so lightweight serverless deployments (e.g. Vercel)
do not require the ~105 MB SciPy/PyWavelets dependency tree.
"""

from pathlib import Path
import numpy as np
from PIL import Image

try:
    import imagehash as _imagehash  # type: ignore
except Exception:
    _imagehash = None


def _bits_to_hex(bits: np.ndarray) -> str:
    flat = bits.astype(np.uint8).ravel()
    val = 0
    for b in flat:
        val = (val << 1) | int(b)
    return f"{val:016x}"


def _dct_matrix(n: int = 32) -> np.ndarray:
    k = np.arange(n)[:, None]
    i = np.arange(n)[None, :]
    mat = np.cos(np.pi * (2 * i + 1) * k / (2 * n))
    mat[0, :] *= np.sqrt(1.0 / n)
    mat[1:, :] *= np.sqrt(2.0 / n)
    return mat


_DCT_32 = _dct_matrix(32)


def compute_phash_hex(img: Image.Image) -> str:
    rgb = img.convert("RGB")
    if _imagehash is not None:
        return str(_imagehash.phash(rgb))
    # Equivalent 64-bit DCT perceptual hash (32x32 grayscale -> 8x8 low-freq median threshold)
    gray = rgb.convert("L").resize((32, 32), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.float64)
    dct = _DCT_32 @ arr @ _DCT_32.T
    low_freq = dct[:8, :8]
    med = float(np.median(low_freq))
    return _bits_to_hex(low_freq > med)


def compute_dhash_hex(img: Image.Image) -> str:
    rgb = img.convert("RGB")
    if _imagehash is not None:
        return str(_imagehash.dhash(rgb))
    # Equivalent 64-bit difference hash (9x8 grayscale horizontal gradient)
    gray = rgb.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.float64)
    diff = arr[:, 1:] > arr[:, :-1]
    return _bits_to_hex(diff)


def compute_ahash_hex(img: Image.Image) -> str:
    rgb = img.convert("RGB")
    if _imagehash is not None:
        return str(_imagehash.average_hash(rgb))
    gray = rgb.convert("L").resize((8, 8), Image.Resampling.LANCZOS)
    arr = np.asarray(gray, dtype=np.float64)
    return _bits_to_hex(arr > float(arr.mean()))


def hamming_distance_hex(hex_a: str, hex_b: str) -> int:
    if _imagehash is not None:
        try:
            return int(_imagehash.hex_to_hash(hex_a) - _imagehash.hex_to_hash(hex_b))
        except Exception:
            pass
    return (int(hex_a, 16) ^ int(hex_b, 16)).bit_count()
