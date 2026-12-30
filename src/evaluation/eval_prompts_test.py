"""Executa as versões de prompt (Baseline Prompt A vs Otimizado Prompt B) nos documentos de teste
e salva as notas (1 ou 0) por item em notas_bootstrap/notas_prompt_A.jsonl e notas_prompt_B.jsonl.
"""
import sys
import os
import json
import time
from pathlib import Path

# Ajustar encoding no Windows e sys.path
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.utils.llm_client import UnifiedLLMClient

# Carregar itens de teste
test_file = Path("corpus/partitions/test_gold.jsonl")
if not test_file.exists():
    raise FileNotFoundError("Execute src/evaluation/partition_dataset.py primeiro.")

with open(test_file, "r", encoding="utf-8") as f:
    test_items = [json.loads(line) for line in f]

print(f"Total de itens no conjunto de teste: {len(test_items)}")

# Carregar chunks para contexto
chunks_map = {}
with open("corpus/chunks.jsonl", "r", encoding="utf-8") as f:
    for line in f:
        c = json.loads(line)
        chunks_map[c.get("chunk_id")] = c.get("text", "")

# Cliente LLM
client = UnifiedLLMClient(provider="groq", model="openai/gpt-oss-120b", temperature=0.0, max_tokens=1000)

# Prompts avaliados
PROMPT_A_SYSTEM = (
    "Você é um historiador especialista. Responda à pergunta histórica em português brasileiro com base no contexto fornecido."
)

PROMPT_B_SYSTEM = (
    "Você é um historiador rigoroso analisando documentos do acervo. "
    "Siga estritamente as diretrizes:\n"
    "1. Responda à pergunta com máxima precisão e fundamentação documental em português brasileiro.\n"
    "2. Se o documento não trouxer dados comprobatórios diretos para a pergunta, declare explicitamente a ausência nas fontes oficiais.\n"
    "3. Nunca repita o texto da pergunta na resposta (evite qualquer tautologia).\n"
    "4. Seja conciso, factual e objetivo."
)

JUDGE_SYSTEM = (
    "Você é um avaliador acadêmico rigoroso de sistemas de QA para História Digital. "
    "Compare a resposta candidata gerada com a resposta de referência (gabarito) e com a evidência histórica.\n"
    "Critérios para nota 1 (Aprovado):\n"
    "- A resposta candidata é semanticamente correta e responde à pergunta com precisão factual.\n"
    "- Não é uma repetição tautológica da pergunta.\n"
    "- Se a pergunta for não respondível pelo acervo, a resposta deve declarar a abstenção de forma justificada.\n"
    "Caso contrário, atribua nota 0 (Reprovado).\n"
    "Retorne EXCLUSIVAMENTE um JSON no formato: {\"score\": 1 ou 0, \"reason\": \"breve justificativa\"}"
)


def evaluate_prompt_version(prompt_name: str, system_prompt: str, out_filename: str):
    print(f"\n--- Iniciando Avaliação: {prompt_name} ---")
    out_path = Path("notas_bootstrap") / out_filename
    records = []

    for i, it in enumerate(test_items, 1):
        q_id = it["id"]
        q_text = it["question"]
        ref_ans = it["reference_answer"]
        cat = it.get("primary_type", "geral")
        
        # Obter texto de contexto
        ev_texts = [e.get("span", "") for e in it.get("evidence", []) if e.get("span")]
        context_str = "\n".join(ev_texts) if ev_texts else "Nenhum documento específico disponível para este item."

        user_msg = f"Documento/Evidência de Contexto:\n{context_str}\n\nPergunta: {q_text}\nResposta:"

        # 1. Gerar resposta com a versão do prompt
        cand_resp = client.call_json(
            prompt=user_msg + "\n\nRetorne JSON: {\"answer\": \"texto da resposta\"}",
            system_prompt=system_prompt
        )
        cand_ans = cand_resp.get("answer", "") if isinstance(cand_resp, dict) else str(cand_resp)

        # 2. Avaliar contra gabarito
        judge_prompt = (
            f"Pergunta: {q_text}\n"
            f"Gabarito (Referência Gold): {ref_ans}\n"
            f"Resposta Candidata: {cand_ans}\n"
            f"Contexto: {context_str}\n\n"
            f"Avalie a resposta candidata."
        )

        judge_res = client.call_json(
            prompt=judge_prompt,
            system_prompt=JUDGE_SYSTEM
        )

        score = 1 if (isinstance(judge_res, dict) and judge_res.get("score") == 1) else 0
        reason = judge_res.get("reason", "") if isinstance(judge_res, dict) else "Sem justificativa"

        rec = {
            "id": q_id,
            "category": cat,
            "question": q_text,
            "reference_answer": ref_ans,
            "candidate_answer": cand_ans,
            "score": score,
            "reason": reason,
            "prompt_version": prompt_name
        }
        records.append(rec)
        print(f"[{i:02d}/{len(test_items):02d}] {q_id} ({cat}): Nota = {score}")
        time.sleep(1.0) # Respeitar rate limits

    with open(out_path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    avg_score = sum(r["score"] for r in records) / len(records)
    print(f"\n[OK] Concluído {prompt_name}! Média: {avg_score:.3f} ({sum(r['score'] for r in records)}/{len(records)})")
    print(f"Salvo em: {out_path}")
    return avg_score


if __name__ == "__main__":
    score_a = evaluate_prompt_version("Prompt A (Baseline)", PROMPT_A_SYSTEM, "notas_prompt_A.jsonl")
    score_b = evaluate_prompt_version("Prompt B (Otimizado)", PROMPT_B_SYSTEM, "notas_prompt_B.jsonl")
    print(f"\n==========================================")
    print(f"Resultado Final:")
    print(f"  Prompt A: {score_a*100:.1f}%")
    print(f"  Prompt B: {score_b*100:.1f}%")
    print(f"==========================================")
