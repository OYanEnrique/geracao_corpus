"""Experimento 2: Avaliação do impacto do tamanho do chunk (800, 1600, 2800 chars) na geração de QA.
Usa 1 amostra do Corpus 1 por categoria (8 categorias) e pontua 0 ou 1 para cada modelo em cada chunk.
"""
import sys
import json
import time
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.preparation.chunker import ContextualSentenceChunker
from src.utils.llm_client import UnifiedLLMClient

CHUNK_CONFIGS = [
    {"size": 800, "overlap": 150, "label": "Pequeno (800)"},
    {"size": 1600, "overlap": 300, "label": "Médio (1600)"},
    {"size": 2800, "overlap": 500, "label": "Grande (2800)"},
]

MODELS = [
    {"id": "20B", "label": "GPT-OSS 20B", "provider": "groq", "model": "openai/gpt-oss-20b"},
    {"id": "27B", "label": "Qwen 3.8 27B", "provider": "groq", "model": "qwen/qwen3.8-27b"},
    {"id": "120B", "label": "GPT-OSS 120B", "provider": "groq", "model": "openai/gpt-oss-120b"},
]

CATEGORIES = ["factual", "temporal", "descriptive", "relational", "comparative", "exploratory", "contradictory", "unanswerable"]

PROMPT_B_SYS = (
    "Você é um especialista em benchmark para História Digital. "
    "Formule uma pergunta da categoria '{category}' e sua resposta em português brasileiro (pt-BR), "
    "100% ancorada no chunk fornecido, sem tautologia. "
    "Retorne EXCLUSIVAMENTE um JSON: {{\"question\": \"...\", \"answer\": \"...\", \"is_unanswerable\": false}}"
)

JUDGE_SYS = (
    "Você é um auditor acadêmico rigoroso. Avalie se a pergunta é clara (pt-BR), "
    "se a resposta é 100% sustentada pelo chunk e se não há tautologia. "
    "Retorne EXCLUSIVAMENTE um JSON: {\"score\": 1 ou 0, \"reason\": \"breve justificativa\"}"
)


def load_sample_doc_text():
    """Carrega um documento representativo do Corpus 1 para segmentação em diferentes tamanhos de chunk."""
    raw_dir = Path("data/raw/piloto_1")
    txt_files = sorted(raw_dir.glob("*.txt"))
    if not txt_files:
        raise FileNotFoundError("Nenhum arquivo .txt encontrado em data/raw/piloto_1")
    # Usar o primeiro discurso com tamanho substancial
    for tf in txt_files:
        content = tf.read_text(encoding="utf-8", errors="replace")
        if len(content) > 4000:
            return tf.stem, content
    return txt_files[0].stem, txt_files[0].read_text(encoding="utf-8", errors="replace")


def main():
    doc_id, text = load_sample_doc_text()
    print(f"Documento base para teste de chunks: {doc_id} ({len(text)} chars)")

    judge_cli = UnifiedLLMClient(provider="groq", model="openai/gpt-oss-120b", temperature=0.0, max_tokens=400)
    notes_dir = Path("notas_bootstrap")
    notes_dir.mkdir(parents=True, exist_ok=True)

    all_results = []
    summary = []

    for cfg in CHUNK_CONFIGS:
        chunker = ContextualSentenceChunker(target_chars=cfg["size"], overlap_chars=cfg["overlap"])
        chunks = chunker.chunk_document(doc_id=doc_id, text=text)
        print(f"\n=== Chunk Size {cfg['size']} chars -> {len(chunks)} chunks gerados ===")
        # Selecionar 1 chunk para cada uma das 8 categorias (distribuídos pelo documento)
        selected_chunks = [chunks[i % len(chunks)] for i in range(len(CATEGORIES))]

        for m in MODELS:
            cli = UnifiedLLMClient(provider=m["provider"], model=m["model"], temperature=0.2, max_tokens=700)
            scores = []
            for cat, ch in zip(CATEGORIES, selected_chunks):
                sys_p = PROMPT_B_SYS.format(category=cat)
                user_p = f"Chunk ID: {ch['chunk_id']} (Index {ch['chunk_index']}/{ch['total_chunks_in_doc']})\nTexto:\n\"{ch['text']}\"\n\nGere JSON:"
                res = cli.call_json(prompt=user_p, system_prompt=sys_p)
                q_txt = res.get("question", "") if isinstance(res, dict) else ""
                a_txt = res.get("answer", "") if isinstance(res, dict) else ""

                if not q_txt or not a_txt or len(q_txt) < 10:
                    score, reason = 0, "Texto vazio ou curto"
                else:
                    jp = f"Chunk: \"{ch['text'][:1500]}\"\nPergunta: \"{q_txt}\"\nResposta: \"{a_txt}\""
                    jr = judge_cli.call_json(prompt=jp, system_prompt=JUDGE_SYS)
                    score = 1 if (isinstance(jr, dict) and jr.get("score") == 1) else 0
                    reason = jr.get("reason", "") if isinstance(jr, dict) else "Erro parse"

                scores.append(score)
                all_results.append({
                    "chunk_size": cfg["size"],
                    "chunk_id": ch["chunk_id"],
                    "chunk_index": ch["chunk_index"],
                    "prev_chunk_id": ch["prev_chunk_id"],
                    "next_chunk_id": ch["next_chunk_id"],
                    "is_sequential_to_prev": ch["is_sequential_to_prev"],
                    "document_id": ch["document_id"],
                    "model": m["id"],
                    "model_label": m["label"],
                    "category": cat,
                    "score": score,
                    "reason": reason
                })
                time.sleep(0.6)

            acc = sum(scores) / len(scores)
            summary.append({
                "chunk_size": cfg["size"],
                "chunk_label": cfg["label"],
                "model": m["id"],
                "model_label": m["label"],
                "accuracy": round(acc, 4),
                "approved": sum(scores),
                "total": len(scores)
            })
            print(f"  Modelo {m['id']} | Chunk {cfg['size']} -> {acc*100:.1f}% ({sum(scores)}/{len(scores)})")

    with open(notes_dir / "exp_chunks_notas.jsonl", "w", encoding="utf-8") as f:
        for r in all_results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    with open(notes_dir / "exp_chunks_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print("\n[OK] Experimento 2 (Tamanhos de Chunk) concluído!")


if __name__ == "__main__":
    main()
