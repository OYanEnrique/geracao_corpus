"""Experimento 1: Avaliação de ganho em função da capacidade da LLM (Gerador vs. Juiz).
Gera datasets com Prompt B para verificação manual e avalia com cada modelo atuando como juiz.
"""
import sys
import json
import time
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.utils.llm_client import UnifiedLLMClient

MODELS = [
    {"id": "20B", "label": "GPT-OSS 20B", "provider": "groq", "model": "openai/gpt-oss-20b", "capacity_order": 1},
    {"id": "27B", "label": "Qwen 3.8 27B", "provider": "groq", "model": "qwen/qwen3.8-27b", "capacity_order": 2},
    {"id": "120B", "label": "GPT-OSS 120B", "provider": "groq", "model": "openai/gpt-oss-120b", "capacity_order": 3},
]

CATEGORIES = ["factual", "temporal", "descriptive", "relational", "comparative", "exploratory", "contradictory", "unanswerable"]

PROMPT_B_SYS = (
    "Você é um especialista em benchmark para História Digital e avaliação de RAG. "
    "Diretrizes rigorosas de formulação:\n"
    "1. Formule uma pergunta relevante para pesquisa histórica da categoria '{category}' baseada estritamente no trecho documental, em português brasileiro (pt-BR).\n"
    "2. A resposta deve ser 100% ancorada no trecho, concisa e informativa.\n"
    "3. PROIBIDO TAUTOLOGIA: a resposta não pode simplesmente repetir ou espelhar as palavras da pergunta.\n"
    "4. Se o trecho não permitir inferência segura (ou categoria unanswerable), defina 'is_unanswerable': true e declare a ausência de comprovação documental.\n"
    "Retorne EXCLUSIVAMENTE um JSON: {{\"question\": \"...\", \"answer\": \"...\", \"is_unanswerable\": false}}"
)

JUDGE_SYS = (
    "Você é um auditor acadêmico rigoroso de pares pergunta/resposta para pesquisa histórica. "
    "Avalie o par gerado com base no trecho documental seguindo 4 critérios eliminatórios:\n"
    "1. Pergunta clara e relevante (em pt-BR).\n"
    "2. Resposta 100% sustentada pelo trecho (sem alucinação externa).\n"
    "3. Ausência de tautologia (a resposta não é mero espelho da pergunta).\n"
    "4. Coerência do rótulo de não-respondibilidade quando aplicável.\n"
    "Atribua score 1 (Aprovado) se cumprir todos os critérios, ou 0 (Reprovado) se falhar em qualquer um.\n"
    "Retorne EXCLUSIVAMENTE um JSON: {\"score\": 1 ou 0, \"reason\": \"justificativa sucinta\"}"
)


def load_sample_16():
    """Seleciona 16 itens (2 por categoria) a partir dos chunks/evidências disponíveis."""
    gold_path = Path("versions/v0.5_piloto1_otimizado_80/questions_gold.jsonl")
    if not gold_path.exists():
        gold_path = Path("corpus/questions_gold.jsonl")
    with open(gold_path, "r", encoding="utf-8") as f:
        items = [json.loads(line) for line in f if line.strip()]

    sample = []
    counts = {c: 0 for c in CATEGORIES}
    for it in items:
        cat = it.get("primary_type", "factual")
        if cat in counts and counts[cat] < 2:
            evs = it.get("evidence", [])
            span = evs[0].get("span", "") if evs else "Trecho documental sem evidência direta para esta questão."
            doc_id = evs[0].get("doc_id", "DOC_ABSTENCAO") if evs else "DOC_ABSTENCAO"
            sample.append({
                "sample_id": f"S_{cat[:4].upper()}_{counts[cat]+1}",
                "category": cat,
                "doc_id": doc_id,
                "span": span
            })
            counts[cat] += 1
    return sample


def main():
    sample = load_sample_16()
    print(f"Amostra carregada: {len(sample)} itens (2 por categoria).")

    cand_dir = Path("corpus/candidates")
    cand_dir.mkdir(parents=True, exist_ok=True)
    notes_dir = Path("notas_bootstrap")
    notes_dir.mkdir(parents=True, exist_ok=True)

    generated_datasets = {}

    # 1. Geração com Prompt B por cada modelo
    for m in MODELS:
        print(f"\n=== Gerando dataset com {m['label']} ===")
        cli = UnifiedLLMClient(provider=m["provider"], model=m["model"], temperature=0.2, max_tokens=800)
        ds = []
        for idx, s in enumerate(sample, 1):
            sys_p = PROMPT_B_SYS.format(category=s["category"])
            user_p = f"Documento: {s['doc_id']}\nCategoria alvo: {s['category']}\nTrecho: \"{s['span']}\"\n\nGere o par JSON:"
            res = cli.call_json(prompt=user_p, system_prompt=sys_p)
            q_txt = res.get("question", "") if isinstance(res, dict) else ""
            a_txt = res.get("answer", "") if isinstance(res, dict) else ""
            is_un = res.get("is_unanswerable", False) if isinstance(res, dict) else False
            item = {
                "id": f"{m['id']}_{s['sample_id']}",
                "generator_model": m["label"],
                "category": s["category"],
                "doc_id": s["doc_id"],
                "span": s["span"],
                "question": q_txt,
                "answer": a_txt,
                "is_unanswerable": bool(is_un)
            }
            ds.append(item)
            print(f"  [{idx:02d}/{len(sample)}] {item['id']} ({s['category']})")
            time.sleep(0.8)

        out_cand = cand_dir / f"exp_capacidade_gen_{m['id']}.jsonl"
        with open(out_cand, "w", encoding="utf-8") as f:
            for it in ds:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        generated_datasets[m["id"]] = ds
        print(f"  [OK] Salvo para verificação manual: {out_cand}")

    # 2. Avaliação cruzada: cada modelo atua como Juiz sobre os datasets gerados
    summary_matrix = []
    for judge_m in MODELS:
        print(f"\n=== Juiz: {judge_m['label']} ===")
        j_cli = UnifiedLLMClient(provider=judge_m["provider"], model=judge_m["model"], temperature=0.0, max_tokens=400)
        for gen_m in MODELS:
            ds = generated_datasets[gen_m["id"]]
            notes = []
            for it in ds:
                if not it["question"] or not it["answer"] or len(it["question"]) < 10:
                    score, reason = 0, "Texto vazio ou curto"
                else:
                    jp = (
                        f"Trecho: \"{it['span']}\"\n"
                        f"Pergunta: \"{it['question']}\"\n"
                        f"Resposta: \"{it['answer']}\"\n"
                        f"Não-respondível: {it['is_unanswerable']}"
                    )
                    jr = j_cli.call_json(prompt=jp, system_prompt=JUDGE_SYS)
                    score = 1 if (isinstance(jr, dict) and jr.get("score") == 1) else 0
                    reason = jr.get("reason", "") if isinstance(jr, dict) else "Erro parse"
                notes.append({
                    "id": it["id"],
                    "category": it["category"],
                    "generator": gen_m["id"],
                    "judge": judge_m["id"],
                    "score": score,
                    "reason": reason
                })
                time.sleep(0.6)

            out_notes = notes_dir / f"exp_cap_gen_{gen_m['id']}_juiz_{judge_m['id']}.jsonl"
            with open(out_notes, "w", encoding="utf-8") as f:
                for n in notes:
                    f.write(json.dumps(n, ensure_ascii=False) + "\n")

            acc = sum(n["score"] for n in notes) / len(notes)
            summary_matrix.append({
                "generator": gen_m["id"],
                "generator_label": gen_m["label"],
                "judge": judge_m["id"],
                "judge_label": judge_m["label"],
                "judge_capacity_order": judge_m["capacity_order"],
                "accuracy": round(acc, 4),
                "approved": sum(n["score"] for n in notes),
                "total": len(notes)
            })
            print(f"  Gen {gen_m['id']} | Juiz {judge_m['id']} -> {acc*100:.1f}% ({sum(n['score'] for n in notes)}/{len(notes)})")

    with open(notes_dir / "exp_capacidade_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary_matrix, f, indent=2, ensure_ascii=False)
    print("\n[OK] Experimento 1 (Capacidade LLM) concluído!")


if __name__ == "__main__":
    main()
