"""Deep-review pass using the ruoli.dev OpenAI-compatible proxy (gpt-5.5).

Reads RUOLI_API_KEY and RUOLI_API_BASE from .env / environment.  Sends the
manuscript main.md + supplementary.md (which contains the full Theorem 1' proof)
along with a careful Nature-Communications-level review prompt.

Outputs are saved to manuscript/gpt55_review_<section>.md so each pass can be
inspected independently.
"""
from __future__ import annotations
import json
import os
import sys
import time
from pathlib import Path

import requests

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv optional; CI/server may export env vars directly

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR   = REPO_ROOT / "manuscript" / "gpt_review"
OUT_DIR.mkdir(parents=True, exist_ok=True)

API_KEY  = os.environ.get("RUOLI_API_KEY")
API_BASE = os.environ.get("RUOLI_API_BASE", "https://ruoli.dev").rstrip("/")
MODEL    = "gpt-5.5"

if not API_KEY:
    sys.exit("RUOLI_API_KEY not set (check .env)")


REVIEW_SYSTEM = """\
You are an experienced reviewer for Nature Communications working on a paper that
combines graph signal processing, multilayer networks, and infrastructure sensing.
Your job is to perform a deep, adversarial review.  Be specific, point to line
numbers / equations / claims, and flag every error or hole, no matter how small.

Output structure (markdown):
  1. SHOWSTOPPERS — issues that would cause rejection or major revision.
  2. SUBSTANTIVE CONCERNS — claims that need stronger evidence or rewording.
  3. MATHEMATICAL CORRECTNESS — specific to the Theorem 1' proof: check every
     lemma, every inequality, every tensor contraction, every assumption.
  4. PRESENTATION & FRAMING — Nature-Comm conventions, abstract clarity,
     figure narrative.
  5. SUGGESTED REVISIONS — concrete edits to address each concern.

Do not be diplomatic.  If something is wrong, say it is wrong and explain why.
"""


def post_chat(messages: list[dict], section_label: str) -> str:
    """Streaming POST so the proxy doesn't 524 on long deep-thinking calls."""
    url = f"{API_BASE}/v1/chat/completions"
    headers = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json",
               "Accept": "text/event-stream"}
    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": 0.2,
        "stream": True,
    }
    msg_chars = sum(len(m["content"]) for m in messages)
    print(f"[{section_label}] POST {url}  model={MODEL}  msg_chars={msg_chars}  (streaming)")
    t0 = time.time()
    chunks: list[str] = []
    with requests.post(url, headers=headers, json=payload, timeout=900, stream=True) as r:
        if r.status_code != 200:
            print("non-200 body (first 500 chars):", r.text[:500])
            r.raise_for_status()
        for line in r.iter_lines(decode_unicode=True):
            if not line: continue
            if line.startswith("data: "):
                data = line[6:].strip()
                if data == "[DONE]": break
                try:
                    obj = json.loads(data)
                    delta = obj["choices"][0].get("delta", {})
                    piece = delta.get("content") or ""
                    if piece:
                        chunks.append(piece)
                        # heartbeat so we know it's alive on long runs
                        if sum(len(c) for c in chunks) % 1024 < len(piece):
                            print(".", end="", flush=True)
                except json.JSONDecodeError:
                    continue
    print()
    elapsed = time.time() - t0
    text = "".join(chunks)
    print(f"[{section_label}] elapsed={elapsed:.1f}s  response_chars={len(text)}")
    return text


def review_section(section: str, prompt: str, main_doc: str):
    messages = [
        {"role": "system", "content": REVIEW_SYSTEM},
        {"role": "user", "content": f"# Document to review\n\n{main_doc}\n\n# Review focus\n\n{prompt}"},
    ]
    response = post_chat(messages, section)
    out = OUT_DIR / f"gpt55_review_{section}.md"
    out.write_text(response, encoding="utf-8")
    print(f"[{section}] saved {out} ({len(response)} chars)")
    return response


def main():
    main_md = (REPO_ROOT / "manuscript" / "main.md").read_text(encoding="utf-8")
    sup_md  = (REPO_ROOT / "manuscript" / "supplementary.md").read_text(encoding="utf-8")

    # Section 1 — Theorem 1' full mathematical audit
    review_section(
        "theorem1prime",
        prompt=(
            "Audit Supplementary Note 1 (Theorem 1') with maximum mathematical "
            "rigour.  Verify every definition, every lemma proof, every tensor "
            "contraction, every operator-norm bound.  Specifically:\n"
            "  - Is Lemma 1's identification of P_Vc L_omega P_Vc with bar_L correct?\n"
            "  - In Lemma 2, is the Kronecker convention `phi_k ⊗ w_k` consistent "
            "    with L^(c) ⊗ I_N throughout?\n"
            "  - In Lemma 3, does the operator-norm bound ||B|| ≤ 2 actually hold,"
            "    or are we conflating sub-matrix norms with full-matrix norms?\n"
            "  - Theorem 1' (T1'-a, T1'-b): is the Stewart 1973 Wielandt-Hoffman "
            "    bound applied correctly?  Is the Davis-Kahan threshold tight?\n"
            "  - Sharpness Example B: re-verify the eigenvalues and check that\n"
            "    rho_l = 1/2 vs rho_bar_L = 3/4 actually holds.\n"
            "  - Is the framing of T1'-b (finite-step convergence) sound?\n"
            "  - Anything that a sharp mathematics reviewer would flag?"
        ),
        main_doc=sup_md,
    )

    # Section 2 — Main manuscript scientific audit
    review_section(
        "main_manuscript",
        prompt=(
            "Audit the main manuscript as if reviewing for Nature Communications.\n"
            "Focus on:\n"
            "  - Abstract claims: are all numerical claims supported by experiments?\n"
            "  - Universal scaling law alpha=0.79: 9 data points enough?  "
            "    Bootstrap CI [0.65, 0.93] — is the methodology sound?\n"
            "  - 'Multiple equivalent sparse representations' as a discovery: "
            "    is the evidence (Jaccard 0.16 mean, similar R^2) actually "
            "    sufficient or could this be a methodological artefact?\n"
            "  - Cross-grid transfer (TAMU Tx -> WECC) at <2% degradation: is\n"
            "    this surprising and meaningful, or could it reflect homogeneous\n"
            "    synthetic-grid construction?\n"
            "  - Economic figures ($7.1B/yr, 26 kt CO2/yr): are the underlying "
            "    assumptions (per-sensor costs, deployment counts) defensible?\n"
            "  - Does the discussion of TAMU V 2k's R^2=0.48 BLUE failure "
            "    accurately reflect what the experiments show?\n"
            "  - Anything else that would weaken the case for Nature Comm "
            "    acceptance?"
        ),
        main_doc=main_md,
    )

    print("done.")


if __name__ == "__main__":
    main()
