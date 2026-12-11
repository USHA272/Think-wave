"""Forensic leak tracing via invisible watermarks, permutation matching, and semantic partial-leak AI."""

import json

import numpy as np

from app.models import CentreBundle, Question
from app.security import aes_gcm_decrypt, extract_invisible_watermark, get_master_kek
from app.services.ai_pipeline import compute_text_embeddings


def trace_leaked_sample(
    leaked_text: str,
    bundles: list[CentreBundle],
    paper_questions: list[Question] | None = None,
    exam_version_questions: dict[int, list[Question]] | None = None,
) -> tuple[int | None, float, dict]:
    """Identify leaking centre (Layers 1-2) or paraphrased partial leak across versions (Layer 3)."""
    # 1. Exact check for invisible zero-width centre watermark
    wm_centre_id = extract_invisible_watermark(leaked_text)
    if wm_centre_id is not None:
        return (
            wm_centre_id,
            99.9,
            {"method": "invisible_unicode_watermark", "decoded_centre_id": wm_centre_id},
        )

    kek = get_master_kek()

    # 2. Structural permutation matching when Unicode markers were stripped (e.g. photo/OCR)
    if paper_questions:
        decrypted_qs = [
            json.loads(aes_gcm_decrypt(kek, q.nonce, q.ciphertext_blob).decode("utf-8"))
            for q in paper_questions
        ]
        appeared: list[tuple[int, int, list[int]]] = []
        for q_idx, q_data in enumerate(decrypted_qs):
            stem_pos = leaked_text.find(q_data["stem"])
            if stem_pos == -1:
                continue
            opt_positions = [leaked_text.find(opt, stem_pos) for opt in q_data["options"]]
            if all(p != -1 for p in opt_positions):
                observed_opt_order = [i for i, _ in sorted(enumerate(opt_positions), key=lambda x: x[1])]
                appeared.append((q_idx, stem_pos, observed_opt_order))

        if appeared:
            appeared_sorted = sorted(appeared, key=lambda x: x[1])
            observed_q_seq = [item[0] for item in appeared_sorted]
            best_centre: int | None = None
            best_hits = 0
            total_checks = 0

            for bundle in bundles:
                perm = json.loads(
                    aes_gcm_decrypt(
                        kek, bundle.option_permutation_map[:12], bundle.option_permutation_map[12:]
                    ).decode("utf-8")
                )
                q_order = perm["question_order"]
                pos_by_q = {q_idx: pos for pos, q_idx in enumerate(q_order)}

                hits = 0
                checks = len(appeared_sorted)
                for q_idx, _, obs_opt_order in appeared_sorted:
                    pos = pos_by_q.get(q_idx)
                    if pos is not None and perm["option_orders"][pos] == obs_opt_order:
                        hits += 1

                if len(observed_q_seq) >= 2:
                    checks += len(observed_q_seq) - 1
                    for a, b in zip(observed_q_seq, observed_q_seq[1:]):
                        if pos_by_q.get(a, -1) < pos_by_q.get(b, -1):
                            hits += 1

                if hits > best_hits:
                    best_hits = hits
                    total_checks = checks
                    best_centre = bundle.centre_id

            if best_centre is not None and best_hits > 0:
                confidence = round((best_hits / max(total_checks, 1)) * 100.0, 2)
                return (
                    best_centre,
                    confidence,
                    {
                        "method": "structural_permutation_matching",
                        "matched_signals": best_hits,
                        "total_signals": total_checks,
                    },
                )

    # 3. Semantic partial-leak & multi-version AI matcher (catches paraphrased/reworded leaks)
    version_map = exam_version_questions or ({1: paper_questions} if paper_questions else {})
    leak_lines = [ln.strip() for ln in leaked_text.splitlines() if len(ln.strip()) >= 12][:10]
    if not leak_lines and len(leaked_text.strip()) >= 8:
        leak_lines = [leaked_text.strip()]

    if leak_lines and version_map:
        leak_vecs = np.asarray(compute_text_embeddings(leak_lines), dtype=np.float32)
        matched_items: list[dict] = []
        best_sim = 0.0
        threshold = 0.65

        for ver_num, q_list in version_map.items():
            if not q_list:
                continue
            q_stems: list[str] = []
            for q_obj in q_list:
                q_plain = json.loads(aes_gcm_decrypt(kek, q_obj.nonce, q_obj.ciphertext_blob).decode("utf-8"))
                q_stems.append(q_plain["stem"])
            q_mat = np.asarray(compute_text_embeddings(q_stems), dtype=np.float32)

            sims = leak_vecs @ q_mat.T
            for l_idx, line in enumerate(leak_lines):
                q_best = int(np.argmax(sims[l_idx]))
                score = float(sims[l_idx, q_best])
                if score > best_sim:
                    best_sim = score
                if score >= threshold:
                    q_obj = q_list[q_best]
                    matched_items.append(
                        {
                            "paper_version": ver_num,
                            "question_id": q_obj.id,
                            "suspected_line": line,
                            "matched_stem": q_stems[q_best],
                            "similarity": round(score, 4),
                        }
                    )

        if matched_items:
            matched_items.sort(key=lambda x: x["similarity"], reverse=True)
            return (
                None,
                round(best_sim * 100.0, 2),
                {
                    "method": "semantic_partial_leak_match",
                    "matched_versions": sorted({m["paper_version"] for m in matched_items}),
                    "matched_questions": matched_items[:10],
                },
            )

    return (
        None,
        0.0,
        {"method": "no_match", "scanned_bundles": len(bundles)},
    )
