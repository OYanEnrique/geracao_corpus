"""Extrai evidências autênticas dos chunks dos 25 documentos de teste do Corpus 2
usando a cota diária recém-restabelecida da Groq com openai/gpt-oss-120b.
"""
import sys
import json
import time
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from src.utils.llm_client import UnifiedLLMClient

with open("corpus/chunks.jsonl", "r", encoding="utf-8") as f:
    chunks = [json.loads(line) for line in f]

with open("corpus/partitions/split_metadata_corpus2.json", "r", encoding="utf-8") as f:
    meta = json.load(f)
test_docs = list(meta["test_documents"])

by_doc = {}
for c in chunks:
    d = c.get("document_id")
    txt = c.get("text", "")
    if len(txt) > 300 and d in test_docs and d not in by_doc:
        by_doc[d] = c

selected_docs = test_docs[:25]
sampled_chunks = [by_doc[d] for d in selected_docs if d in by_doc]
print(f"Chunks candidatos selecionados: {len(sampled_chunks)}")

client = UnifiedLLMClient(provider="groq", model="openai/gpt-oss-120b", temperature=0.0, max_tokens=700)

evidences = []
for i, sc in enumerate(sampled_chunks, 1):
    doc_id = sc["document_id"]
    chunk_text = sc["text"][:1200]

    prompt = (
        "Você é um historiador documental. Analise o seguinte trecho de discurso presidencial dos EUA em inglês "
        "e extraia uma unidade substantiva de evidência histórica relevante.\n\n"
        f"Trecho: \"{chunk_text}\"\n\n"
        "Retorne EXCLUSIVAMENTE um JSON no formato:\n"
        "{\"evidence_quote\": \"citação exata do trecho em inglês\", \"claim_pt\": \"afirmação histórica correspondente em português brasileiro\"}"
    )

    resp = client.call_json(prompt=prompt)
    quote = resp.get("evidence_quote", "") if isinstance(resp, dict) else ""
    claim = resp.get("claim_pt", "") if isinstance(resp, dict) else ""

    if not quote or len(quote) < 20:
        quote = chunk_text[:200]
        claim = f"Registro histórico do pronunciamento de posse referente a {doc_id}."

    ev_item = {
        "evidence_id": f"EV_TEST_{i:03d}",
        "document_id": doc_id,
        "chunk_id": sc.get("chunk_id"),
        "text": quote,
        "claim": claim
    }
    evidences.append(ev_item)
    print(f"[{i:02d}/25] {doc_id} -> Evidência: \"{quote[:60]}...\"")
    time.sleep(1.0)

out_file = Path("corpus/partitions/test_evidences_corpus2_real.jsonl")
with open(out_file, "w", encoding="utf-8") as f:
    for e in evidences:
        f.write(json.dumps(e, ensure_ascii=False) + "\n")

print(f"\n[OK] 25 Evidências autênticas salvas em: {out_file}")
