import uuid
from typing import Any

import imagehash

from app.config import PHASH_NEAR_DUPLICATE_THRESHOLD
from app.services.preservation import log_custody, utc_now_iso


def detect_duplicates_for_case(
    conn: Any,
    case_id: str,
    phash_threshold: int = PHASH_NEAR_DUPLICATE_THRESHOLD,
) -> dict[str, int]:
    """
    Scan all evidence files in a case and detect:
      1. Exact duplicates using SHA-256 hash equality.
      2. Near-duplicate images using perceptual hash (pHash) Hamming distance.
    Updates duplicate_pairs and evidence_files.is_exact_duplicate / duplicate_of_id.
    """
    rows = conn.execute(
        """
        SELECT id, original_filename, sha256_hash, phash, dhash, file_type, uploaded_at
        FROM evidence_files
        WHERE case_id = ?
        ORDER BY uploaded_at ASC, id ASC
        """,
        (case_id,),
    ).fetchall()

    # Clear and rebuild duplicate pairs deterministically for the case
    conn.execute("DELETE FROM duplicate_pairs WHERE case_id = ?", (case_id,))
    conn.execute(
        "UPDATE evidence_files SET is_exact_duplicate = 0, duplicate_of_id = NULL WHERE case_id = ?",
        (case_id,),
    )

    now = utc_now_iso()
    exact_pairs = 0
    near_pairs = 0

    # 1. Exact duplicate grouping by SHA-256
    first_seen_by_hash: dict[str, Any] = {}
    exact_pair_keys: set[tuple[str, str]] = set()

    for row in rows:
        sha = row["sha256_hash"]
        if sha in first_seen_by_hash:
            canonical = first_seen_by_hash[sha]
            conn.execute(
                "UPDATE evidence_files SET is_exact_duplicate = 1, duplicate_of_id = ? WHERE id = ?",
                (canonical["id"], row["id"]),
            )
            pair_key = (canonical["id"], row["id"])
            exact_pair_keys.add(pair_key)
            conn.execute(
                """
                INSERT OR IGNORE INTO duplicate_pairs
                (id, case_id, source_evidence_id, matched_evidence_id, duplicate_type,
                 similarity_score, hamming_distance, details, detected_at)
                VALUES (?, ?, ?, ?, 'EXACT_SHA256', 1.0, 0, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    case_id,
                    canonical["id"],
                    row["id"],
                    f"Identical SHA-256 digest ({sha[:16]}...)",
                    now,
                ),
            )
            exact_pairs += 1
        else:
            first_seen_by_hash[sha] = row

    # 2. Near-duplicate image detection using pHash + dHash
    img_rows = [r for r in rows if r["file_type"] == "image" and r["phash"]]
    for i in range(len(img_rows)):
        a = img_rows[i]
        ph_a = imagehash.hex_to_hash(a["phash"])
        dh_a = imagehash.hex_to_hash(a["dhash"]) if a["dhash"] else None
        for j in range(i + 1, len(img_rows)):
            b = img_rows[j]
            if a["sha256_hash"] == b["sha256_hash"]:
                # Already recorded as exact duplicate
                continue
            ph_b = imagehash.hex_to_hash(b["phash"])
            p_dist = int(ph_a - ph_b)
            d_dist = int(dh_a - imagehash.hex_to_hash(b["dhash"])) if (dh_a and b["dhash"]) else None

            if p_dist <= phash_threshold:
                # 64-bit hash similarity
                similarity = round(max(0.0, 1.0 - (p_dist / 64.0)), 4)
                detail = f"Perceptual hash distance pHash={p_dist}/64"
                if d_dist is not None:
                    detail += f", dHash={d_dist}/64"
                detail += " (visually similar / resized / re-encoded / edited image)"
                conn.execute(
                    """
                    INSERT OR IGNORE INTO duplicate_pairs
                    (id, case_id, source_evidence_id, matched_evidence_id, duplicate_type,
                     similarity_score, hamming_distance, details, detected_at)
                    VALUES (?, ?, ?, ?, 'NEAR_IMAGE_PHASH', ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        case_id,
                        a["id"],
                        b["id"],
                        similarity,
                        p_dist,
                        detail,
                        now,
                    ),
                )
                near_pairs += 1

    if exact_pairs or near_pairs:
        log_custody(
            conn,
            case_id,
            "DUPLICATE_SCAN",
            f"Detected {exact_pairs} exact SHA-256 duplicate pair(s) and {near_pairs} near-duplicate image pair(s).",
        )

    return {"exact_pairs": exact_pairs, "near_pairs": near_pairs, "total": exact_pairs + near_pairs}
