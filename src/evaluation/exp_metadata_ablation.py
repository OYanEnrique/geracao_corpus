"""Experimento de Ablação: Geração de QA Sem Metadados vs. Com Metadados (Sequenciais e Documentais).
Avalia o ganho real de qualidade ao fornecer metadados do chunk e do documento ao gerador.
"""
import sys
import json
import time
import numpy as np
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.preparation.chunker import ContextualSentenceChunker
from src.utils.llm_client import UnifiedLLMClient

CATEGORIES = ["factual", "temporal", "descriptive", "relational", "comparative", "exploratory", "contradictory", "unanswerable"]

PROMPT_B_SYS = (
    "Você é um especialista em benchmark para História Digital e avaliação de RAG. "
    "Diretrizes rigorosas de formulação:\n"
    "1. Formule uma pergunta relevante para pesquisa histórica da categoria '{category}' em português brasileiro (pt-BR).\n"
    "2. A resposta deve ser 100% ancorada no trecho fornecido, concisa e informativa.\n"
    "3. PROIBIDO TAUTOLOGIA: a resposta não pode simplesmente repetir ou espelhar as palavras da pergunta.\n"
    "4. Se o trecho não permitir inferência segura (ou categoria unanswerable), defina 'is_unanswerable': true e declare a ausência de comprovação.\n"
    "Retorne EXCLUSIVAMENTE um JSON: {{\"question\": \"...\", \"answer\": \"...\", \"is_unanswerable\": false}}"
)

JUDGE_SYS = (
    "Você é um auditor acadêmico rigoroso de pares pergunta/resposta para pesquisa histórica. "
    "Avalie o par gerado com base no trecho documental seguindo 4 critérios:\n"
    "1. Pergunta clara, contextualizada e relevante (em pt-BR).\n"
    "2. Resposta 100% sustentada pelo trecho (sem alucinação externa).\n"
    "3. Ausência de tautologia (a resposta não é mero espelho da pergunta).\n"
    "4. Coerência do rótulo de não-respondibilidade quando aplicável.\n"
    "Atribua score 1 (Aprovado) se cumprir todos os critérios, ou 0 (Reprovado).\n"
    "Retorne EXCLUSIVAMENTE um JSON: {\"score\": 1 ou 0, \"reason\": \"justificativa sucinta\"}"
)


def load_sample_chunks(raw_dir_str: str = "data/raw/piloto_1"):
    """Carrega chunks representativos cobrindo 100% dos documentos do corpus informado."""
    raw_dir = Path(raw_dir_str)
    txt_files = sorted(raw_dir.glob("*.txt"))
    chunker = ContextualSentenceChunker(target_chars=800, overlap_chars=150)

    all_chunks = []
    per_doc = 1 if len(txt_files) > 20 else 2
    for tf in txt_files:
        text = tf.read_text(encoding="utf-8", errors="replace")
        chs = chunker.chunk_document(doc_id=tf.stem, text=text)
        if chs:
            all_chunks.append(chs[0])
            if per_doc == 2 and len(chs) > 1:
                all_chunks.append(chs[len(chs) // 2])
    return all_chunks, raw_dir.name


def bootstrap_ci(scores, n_iter=10000, seed=42):
    arr = np.array(scores, dtype=float)
    rng = np.random.default_rng(seed)
    means = [np.mean(rng.choice(arr, size=len(arr), replace=True)) for _ in range(n_iter)]
    return float(np.mean(arr)), float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def main():
    raw_dir_arg = sys.argv[1] if len(sys.argv) > 1 else "data/raw/piloto_1"
    chunks, corpus_name = load_sample_chunks(raw_dir_arg)
    print(f"Corpus '{corpus_name}' completo carregado: {len(chunks)} chunks cobrindo todos os documentos.")

    gen_cli = UnifiedLLMClient(provider="groq", model="qwen/qwen3.8-27b", temperature=0.2, max_tokens=700)
    judge_cli = UnifiedLLMClient(provider="groq", model="openai/gpt-oss-120b", temperature=0.0, max_tokens=400)

    notes_dir = Path("notas_bootstrap")
    notes_dir.mkdir(parents=True, exist_ok=True)

    results = {"sem_metadados": [], "com_metadados": []}

    for mode in ["sem_metadados", "com_metadados"]:
        print(f"\n=== Executando modo: {mode.upper()} ===")
        for idx, ch in enumerate(chunks):
            cat = CATEGORIES[idx % len(CATEGORIES)]
            sys_p = PROMPT_B_SYS.format(category=cat)

            if mode == "sem_metadados":
                user_p = f"Trecho:\n\"{ch['text']}\"\n\nGere o par JSON:"
            else:
                meta_str = (
                    f"Documento: {ch['document_id']} | "
                    f"Chunk: {ch['chunk_id']} ({ch['chunk_index']}/{ch['total_chunks_in_doc']}) | "
                    f"Anterior: {ch['prev_chunk_id']} | Próximo: {ch['next_chunk_id']} | "
                    f"Sequencial: {ch['is_sequential_to_prev']}"
                )
                user_p = f"Metadados: {meta_str}\nTrecho:\n\"{ch['text']}\"\n\nGere o par JSON:"

            res = gen_cli.call_json(prompt=user_p, system_prompt=sys_p)
            q_txt = res.get("question", "") if isinstance(res, dict) else ""
            a_txt = res.get("answer", "") if isinstance(res, dict) else ""
            is_un = res.get("is_unanswerable", False) if isinstance(res, dict) else False

            if not q_txt or not a_txt or len(q_txt) < 10:
                score, reason = 0, "Texto vazio ou curto"
            else:
                jp = f"Trecho: \"{ch['text']}\"\nPergunta: \"{q_txt}\"\nResposta: \"{a_txt}\"\nNão-respondível: {is_un}"
                jr = judge_cli.call_json(prompt=jp, system_prompt=JUDGE_SYS)
                score = 1 if (isinstance(jr, dict) and jr.get("score") == 1) else 0
                reason = jr.get("reason", "") if isinstance(jr, dict) else "Erro parse"

            rec = {
                "id": f"{mode[:3].upper()}_{idx+1:02d}",
                "mode": mode,
                "category": cat,
                "chunk_id": ch["chunk_id"],
                "score": score,
                "reason": reason,
                "question": q_txt,
                "answer": a_txt
            }
            results[mode].append(rec)
            print(f"  [{idx+1:02d}/{len(chunks):02d}] {cat} ({ch['document_id']}) -> Nota: {score}")
            time.sleep(0.7)

        out_f = notes_dir / f"exp_metadados_{corpus_name}_{mode}.jsonl"
        with open(out_f, "w", encoding="utf-8") as f:
            for r in results[mode]:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Bootstrap comparativo
    s_sem = [r["score"] for r in results["sem_metadados"]]
    s_com = [r["score"] for r in results["com_metadados"]]
    m_sem, lo_sem, hi_sem = bootstrap_ci(s_sem)
    m_com, lo_com, hi_com = bootstrap_ci(s_com)

    summary = {
        "sem_metadados": {"approved": sum(s_sem), "total": len(s_sem), "mean": m_sem, "ci_95": [lo_sem, hi_sem]},
        "com_metadados": {"approved": sum(s_com), "total": len(s_com), "mean": m_com, "ci_95": [lo_com, hi_com]},
        "gain_pp": round((m_com - m_sem) * 100, 2)
    }
    with open(notes_dir / f"exp_metadados_{corpus_name}_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print("\n=======================================================")
    print(f"Sem Metadados: {m_sem*100:.1f}% ({sum(s_sem)}/{len(s_sem)}) [IC 95%: {lo_sem*100:.1f}% - {hi_sem*100:.1f}%]")
    print(f"Com Metadados: {m_com*100:.1f}% ({sum(s_com)}/{len(s_com)}) [IC 95%: {lo_com*100:.1f}% - {hi_com*100:.1f}%]")
    print(f"Ganho com Metadados: {summary['gain_pp']:+.1f} p.p.")
    print("=======================================================")


if __name__ == "__main__":
    main()
