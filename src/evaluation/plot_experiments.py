"""Gera os 4 gráficos analíticos dos experimentos em relatorios/figuras/."""
import sys
import json
import numpy as np
import matplotlib.pyplot as plt
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

FIG_DIR = Path("relatorios/figuras")
FIG_DIR.mkdir(parents=True, exist_ok=True)
NOTES_DIR = Path("notas_bootstrap")

plt.rcParams["figure.dpi"] = 150
plt.rcParams["axes.grid"] = True
plt.rcParams["grid.alpha"] = 0.3


def bootstrap_ci(scores, n_iter=5000, seed=42):
    arr = np.array(scores, dtype=float)
    if len(arr) == 0:
        return 0.0, 0.0, 0.0
    rng = np.random.default_rng(seed)
    means = [np.mean(rng.choice(arr, size=len(arr), replace=True)) for _ in range(n_iter)]
    mean = float(np.mean(arr))
    low, high = np.percentile(means, [2.5, 97.5])
    return mean, float(low), float(high)


def plot_1_judge_capacity():
    """Gráfico 1: Capacidade da LLM (Juízes) vs Taxa de Acerto/Aprovação."""
    summary_path = NOTES_DIR / "exp_capacidade_summary.json"
    if not summary_path.exists():
        print("[Aviso] exp_capacidade_summary.json não encontrado.")
        return
    data = json.loads(summary_path.read_text(encoding="utf-8"))

    # Agrupar por juiz (ordenado por capacidade)
    judges = sorted({(d["judge_capacity_order"], d["judge"], d["judge_label"]) for d in data})
    x_labels = [j[2] for j in judges]
    means, err_low, err_high = [], [], []

    for _, j_id, _ in judges:
        scores = []
        for f in NOTES_DIR.glob(f"exp_cap_gen_*_juiz_{j_id}.jsonl"):
            for line in f.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    scores.append(json.loads(line)["score"])
        m, lo, hi = bootstrap_ci(scores)
        means.append(m * 100)
        err_low.append((m - lo) * 100)
        err_high.append((hi - m) * 100)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.errorbar(x_labels, means, yerr=[err_low, err_high], fmt="-o", capsize=6, linewidth=2.5, markersize=8, color="#1f77b4")
    for i, v in enumerate(means):
        ax.text(i, v + err_high[i] + 1.5, f"{v:.1f}%", ha="center", fontweight="bold")
    ax.set_title("Capacidade do Modelo Juiz vs. Taxa de Aprovação (IC 95%)")
    ax.set_xlabel("Capacidade da LLM (Juiz)")
    ax.set_ylabel("Taxa de Aprovação (%)")
    ax.set_ylim(0, 110)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "01_capacidade_juiz_vs_acerto.png")
    plt.close()
    print("[OK] Gráfico 1 salvo.")


def plot_2_and_3_by_category():
    """Gráfico 2: Barras de Taxa de Acerto vs Categoria (por Modelo Gerador).
    Gráfico 3: Média e IC 95% (Bootstrap) por Categoria de Pergunta."""
    files = list(NOTES_DIR.glob("exp_cap_gen_*_juiz_120B.jsonl"))
    if not files:
        files = list(NOTES_DIR.glob("exp_cap_gen_*_juiz_*.jsonl"))
    if not files:
        print("[Aviso] Notas por categoria não encontradas.")
        return

    categories = ["factual", "temporal", "descriptive", "relational", "comparative", "exploratory", "contradictory", "unanswerable"]
    by_gen_cat = {}
    all_by_cat = {c: [] for c in categories}

    for f in files:
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            g = r["generator"]
            c = r["category"]
            if c in all_by_cat:
                all_by_cat[c].append(r["score"])
                by_gen_cat.setdefault(g, {cat: [] for cat in categories})[c].append(r["score"])

    # Gráfico 2: Barras agrupadas por gerador
    gens = sorted(by_gen_cat.keys())
    x = np.arange(len(categories))
    width = 0.25
    fig, ax = plt.subplots(figsize=(11, 5))
    for i, g in enumerate(gens):
        vals = [np.mean(by_gen_cat[g][c]) * 100 if by_gen_cat[g][c] else 0 for c in categories]
        ax.bar(x + i * width, vals, width, label=f"Gerador {g}")
    ax.set_xticks(x + width * (len(gens) - 1) / 2)
    ax.set_xticklabels([c.capitalize() for c in categories], rotation=25, ha="right")
    ax.set_ylabel("Taxa de Acerto (%)")
    ax.set_title("Taxa de Acerto por Categoria de Pergunta e Modelo Gerador")
    ax.set_ylim(0, 110)
    ax.legend()
    plt.tight_layout()
    plt.savefig(FIG_DIR / "02_acerto_por_categoria_modelos.png")
    plt.close()
    print("[OK] Gráfico 2 salvo.")

    # Gráfico 3: Média e IC 95% por categoria
    means, err_lo, err_hi = [], [], []
    for c in categories:
        m, lo, hi = bootstrap_ci(all_by_cat[c])
        means.append(m * 100)
        err_lo.append((m - lo) * 100)
        err_hi.append((hi - m) * 100)

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.bar(categories, means, yerr=[err_lo, err_hi], capsize=5, color="#2ca02c", alpha=0.8)
    ax.set_xticklabels([c.capitalize() for c in categories], rotation=25, ha="right")
    ax.set_ylabel("Média de Acerto (%)")
    ax.set_title("Média e Intervalo de Confiança (IC 95% Bootstrap) por Categoria")
    ax.set_ylim(0, 115)
    plt.tight_layout()
    plt.savefig(FIG_DIR / "03_media_ic95_por_categoria.png")
    plt.close()
    print("[OK] Gráfico 3 salvo.")


def plot_4_chunk_sizes():
    """Gráfico 4: Tamanho do Chunk vs Taxa de Acerto por Modelo."""
    summary_path = NOTES_DIR / "exp_chunks_summary.json"
    if not summary_path.exists():
        print("[Aviso] exp_chunks_summary.json não encontrado.")
        return
    data = json.loads(summary_path.read_text(encoding="utf-8"))

    sizes = sorted({d["chunk_size"] for d in data})
    models = sorted({d["model"] for d in data})

    fig, ax = plt.subplots(figsize=(9, 5))
    for m in models:
        vals = []
        for s in sizes:
            match = [d["accuracy"] * 100 for d in data if d["model"] == m and d["chunk_size"] == s]
            vals.append(match[0] if match else 0)
        ax.plot([str(s) for s in sizes], vals, marker="s", linewidth=2.2, markersize=8, label=f"Modelo {m}")

    ax.set_title("Impacto do Tamanho do Chunk na Qualidade da Geração por Modelo")
    ax.set_xlabel("Tamanho do Chunk (caracteres)")
    ax.set_ylabel("Taxa de Acerto (%)")
    ax.set_ylim(0, 110)
    ax.legend()
    plt.tight_layout()
    plt.savefig(FIG_DIR / "04_tamanho_chunk_vs_modelo.png")
    plt.close()
    print("[OK] Gráfico 4 salvo.")


if __name__ == "__main__":
    plot_1_judge_capacity()
    plot_2_and_3_by_category()
    plot_4_chunk_sizes()
    print("\n[OK] Todos os gráficos gerados em relatorios/figuras/")
