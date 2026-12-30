"""Script de particionamento do dataset de 80 perguntas em Treino (~30% docs) e Teste (~70% docs)."""
import json
from pathlib import Path

train_docs = {
    "DISCURSO_1985_SARNEY",
    "DISCURSO_1990_COLLOR",
    "DISCURSO_1992_ITAMAR",
    "DISCURSO_1995_FHC"
}

test_docs = {
    "DISCURSO_1999_FHC",
    "DISCURSO_2003_LULA",
    "DISCURSO_2007_LULA",
    "DISCURSO_2011_DILMA",
    "DISCURSO_2015_DILMA",
    "DISCURSO_2016_TEMER",
    "DISCURSO_2019_BOLSONARO",
    "DISCURSO_2023_LULA"
}

with open("corpus/questions_gold.jsonl", "r", encoding="utf-8") as f:
    items = [json.loads(line) for line in f]

train_items = []
test_items = []

for it in items:
    docs = set(e["doc_id"] for e in it.get("evidence", []))
    if not docs:
        # Pergunta não respondível (abstenção)
        test_items.append(it)
    elif docs.issubset(train_docs):
        train_items.append(it)
    elif docs.issubset(test_docs):
        test_items.append(it)
    else:
        # Cruzamento: se tem mais do test set, vai pro test, senão train
        test_overlap = len(docs.intersection(test_docs))
        train_overlap = len(docs.intersection(train_docs))
        if test_overlap >= train_overlap:
            test_items.append(it)
        else:
            train_items.append(it)

out_dir = Path("corpus/partitions")
out_dir.mkdir(parents=True, exist_ok=True)

with open(out_dir / "train_gold.jsonl", "w", encoding="utf-8") as f:
    for it in train_items:
        f.write(json.dumps(it, ensure_ascii=False) + "\n")

with open(out_dir / "test_gold.jsonl", "w", encoding="utf-8") as f:
    for it in test_items:
        f.write(json.dumps(it, ensure_ascii=False) + "\n")

split_meta = {
    "train_documents": sorted(list(train_docs)),
    "test_documents": sorted(list(test_docs)),
    "train_documents_count": len(train_docs),
    "test_documents_count": len(test_docs),
    "train_ratio_docs": len(train_docs) / 12.0,
    "test_ratio_docs": len(test_docs) / 12.0,
    "train_items_count": len(train_items),
    "test_items_count": len(test_items)
}

with open(out_dir / "split_metadata.json", "w", encoding="utf-8") as f:
    json.dump(split_meta, f, indent=2, ensure_ascii=False)

print(f"[OK] Particionamento concluido:")
print(f"  Treino: {len(train_items)} itens em {len(train_docs)} documentos")
print(f"  Teste: {len(test_items)} itens em {len(test_docs)} documentos")
