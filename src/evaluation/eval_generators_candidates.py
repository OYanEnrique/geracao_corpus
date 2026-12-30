"""Gera os dois mini-datasets candidatos (A vs B) a partir dos 8 documentos de teste
e executa a auditoria/verificação interna registrando notas em notas_bootstrap/.
"""
import sys
import json
import time
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.utils.llm_client import UnifiedLLMClient

# 1. Carregar documentos e evidências dos 8 discursos de teste
with open("corpus/partitions/split_metadata.json", "r", encoding="utf-8") as f:
    meta = json.load(f)
test_docs = set(meta["test_documents"])

with open("corpus/evidences.jsonl", "r", encoding="utf-8") as f:
    all_ev = [json.loads(line) for line in f]

test_evidences = [e for e in all_ev if e.get("document_id") in test_docs]
print(f"Total de evidências dos 8 documentos de teste: {len(test_evidences)}")

# Selecionar 25 evidências amostrais bem distribuídas entre os documentos de teste
sampled_ev = test_evidences[:25]
client = UnifiedLLMClient(provider="groq", model="openai/gpt-oss-120b", temperature=0.2, max_tokens=900)
judge_client = UnifiedLLMClient(provider="groq", model="openai/gpt-oss-20b", temperature=0.0, max_tokens=600)

# Prompts de Geração
PROMPT_GEN_A_SYS = (
    "Você é um gerador de perguntas e respostas para um dataset de história brasileira contemporânea. "
    "A partir do trecho documental fornecido, crie uma pergunta e uma resposta fundamentada em português brasileiro. "
    "Retorne EXCLUSIVAMENTE um JSON: {\"question\": \"...\", \"answer\": \"...\", \"is_unanswerable\": false}"
)

PROMPT_GEN_B_SYS = (
    "Você é um especialista em benchmark para História Digital e avaliação de RAG. "
    "Diretrizes rigorosas de formulação:\n"
    "1. Formule uma pergunta relevante para pesquisa histórica baseada estritamente no trecho documental.\n"
    "2. A resposta deve ser 100% ancorada no trecho, concisa e informativa.\n"
    "3. PROIBIDO TAUTOLOGIA: a resposta não pode simplesmente repetir ou espelhar as palavras da pergunta.\n"
    "4. Se o trecho não permitir inferência segura, formule uma pergunta histórica com 'is_unanswerable': true "
    "e responda declarando a ausência de comprovação documental.\n"
    "Retorne EXCLUSIVAMENTE um JSON: {\"question\": \"...\", \"answer\": \"...\", \"is_unanswerable\": false}"
)

JUDGE_SYS = (
    "Você é um auditor acadêmico rigoroso de pares pergunta/resposta para pesquisa histórica. "
    "Avalie o par gerado com base no trecho documental fornecido seguindo 4 critérios eliminatórios:\n"
    "1. Pergunta clara e com relevância historiográfica.\n"
    "2. Resposta sustentada pelo trecho (sem alucinação ou suposição externa).\n"
    "3. Ausência de tautologia (a resposta não é mero espelho do enunciado).\n"
    "4. Coerência do rótulo de não-respondibilidade quando aplicável.\n"
    "Se o par cumprir com excelência todos os critérios, atribua score 1 (Aprovado). "
    "Se falhar em qualquer um, atribua score 0 (Reprovado).\n"
    "Retorne EXCLUSIVAMENTE um JSON: {\"score\": 1 ou 0, \"reason\": \"justificativa sucinta\"}"
)


def run_candidate_pipeline(gen_name: str, sys_prompt: str, out_cand_file: Path, out_notes_file: Path):
    print(f"\n=======================================================")
    print(f" Executando Gerador: {gen_name}")
    print(f"=======================================================")
    candidates = []
    notes = []

    for idx, ev in enumerate(sampled_ev, 1):
        doc_id = ev.get("document_id")
        span_text = ev.get("text") or ev.get("claim", "")
        ev_id = ev.get("evidence_id", f"EV_{idx:03d}")

        gen_user = f"Documento: {doc_id}\nTrecho Documental: \"{span_text}\"\n\nCrie o par Pergunta e Resposta:"
        gen_res = client.call_json(prompt=gen_user, system_prompt=sys_prompt)

        q_txt = gen_res.get("question", "") if isinstance(gen_res, dict) else ""
        a_txt = gen_res.get("answer", "") if isinstance(gen_res, dict) else ""
        is_unans = gen_res.get("is_unanswerable", False) if isinstance(gen_res, dict) else False

        cand_item = {
            "id": f"{gen_name[:3].upper()}_{idx:03d}",
            "doc_id": doc_id,
            "evidence_id": ev_id,
            "evidence_text": span_text,
            "question": q_txt,
            "answer": a_txt,
            "is_unanswerable": bool(is_unans)
        }
        candidates.append(cand_item)

        # Regra automática inicial: campos não vazios e ausência de sobreposição > 85%
        words_q = set(q_txt.lower().split())
        words_a = set(a_txt.lower().split())
        overlap = len(words_q.intersection(words_a)) / max(len(words_a), 1) if words_a else 1.0

        if not q_txt or not a_txt or len(q_txt) < 15 or len(a_txt) < 10:
            score = 0
            reason = "Falha em regra estrutural (texto vazio ou excessivamente curto)."
        elif overlap > 0.85:
            score = 0
            reason = f"Falha mecânica: sobreposição lexical excessiva de {overlap*100:.1f}% (tautologia)."
        else:
            # Avaliação com Juiz LLM
            judge_prompt = (
                f"Trecho Documental: \"{span_text}\"\n"
                f"Pergunta Candidata: \"{q_txt}\"\n"
                f"Resposta Candidata: \"{a_txt}\"\n"
                f"Classificada como Não Respondível: {is_unans}\n\n"
                f"Avalie a qualidade interna do par."
            )
            judge_res = judge_client.call_json(prompt=judge_prompt, system_prompt=JUDGE_SYS)
            score = 1 if (isinstance(judge_res, dict) and judge_res.get("score") == 1) else 0
            reason = judge_res.get("reason", "Avaliado pelo auditor") if isinstance(judge_res, dict) else "Erro de parse"

        note_item = {
            "id": cand_item["id"],
            "doc_id": doc_id,
            "score": score,
            "reason": reason,
            "overlap_ratio": round(overlap, 3),
            "question": q_txt,
            "answer": a_txt
        }
        notes.append(note_item)
        print(f"[{idx:02d}/{len(sampled_ev):02d}] {cand_item['id']} ({doc_id}) -> Nota: {score} | {reason[:60]}")
        time.sleep(1.2) # Intervalo preventivo de taxa de requisições

    # Salvar dataset candidato
    with open(out_cand_file, "w", encoding="utf-8") as f:
        for c in candidates:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    # Salvar notas
    with open(out_notes_file, "w", encoding="utf-8") as f:
        for n in notes:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")

    total_valid = sum(n["score"] for n in notes)
    pct = (total_valid / len(notes)) * 100
    print(f"\n[OK] {gen_name}: {total_valid}/{len(notes)} pares aprovados ({pct:.1f}%)")
    print(f"Candidatos salvos em: {out_cand_file}")
    print(f"Notas salvas em: {out_notes_file}")
    return total_valid / len(notes)


if __name__ == "__main__":
    cand_dir = Path("corpus/candidates")
    cand_dir.mkdir(parents=True, exist_ok=True)
    notes_dir = Path("notas_bootstrap")
    notes_dir.mkdir(parents=True, exist_ok=True)

    acc_a = run_candidate_pipeline(
        gen_name="Gerador_A_Baseline",
        sys_prompt=PROMPT_GEN_A_SYS,
        out_cand_file=cand_dir / "dataset_candidato_A.jsonl",
        out_notes_file=notes_dir / "notas_gerador_A.jsonl"
    )

    acc_b = run_candidate_pipeline(
        gen_name="Gerador_B_Estruturado",
        sys_prompt=PROMPT_GEN_B_SYS,
        out_cand_file=cand_dir / "dataset_candidato_B.jsonl",
        out_notes_file=notes_dir / "notas_gerador_B.jsonl"
    )
    print("\nExecução de geração e auditoria concluída com sucesso!")
