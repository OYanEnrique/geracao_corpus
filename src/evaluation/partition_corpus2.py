"""Particionamento formal do Corpus 2 em Treino (~30% docs / 17 discursos) e Teste (~70% docs / 40 discursos)."""
import json
from pathlib import Path

with open("corpus/documents.jsonl", "r", encoding="utf-8") as f:
    docs = [json.loads(line) for line in f]

doc_ids = [d["document_id"] for d in docs]
n_train = int(len(doc_ids) * 0.30)  # 17 documentos
train_docs = doc_ids[:n_train]
test_docs = doc_ids[n_train:]

meta = {
    "corpus": "Corpus 2 (Discursos Presidenciais dos EUA 1789-2013)",
    "total_documents": len(doc_ids),
    "train_documents_count": len(train_docs),
    "test_documents_count": len(test_docs),
    "train_ratio": round(len(train_docs) / len(doc_ids), 3),
    "test_ratio": round(len(test_docs) / len(doc_ids), 3),
    "train_documents": train_docs,
    "test_documents": test_docs
}

out_file = Path("corpus/partitions/split_metadata_corpus2.json")
with open(out_file, "w", encoding="utf-8") as f:
    json.dump(meta, f, indent=2, ensure_ascii=False)

print(f"[OK] Metadados de split do Corpus 2 salvos em: {out_file}")
print(f"  Treino: {len(train_docs)} documentos ({train_docs[0]} a {train_docs[-1]})")
print(f"  Teste: {len(test_docs)} documentos ({test_docs[0]} a {test_docs[-1]})")
