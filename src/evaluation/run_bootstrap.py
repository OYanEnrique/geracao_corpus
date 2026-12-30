"""Script de reamostragem Bootstrap para cálculo de intervalos de confiança (IC 95%)
e significância estatística das notas salvas em notas_bootstrap/, sem novas chamadas à LLM.
"""
import json
import numpy as np
from pathlib import Path

# Fixar semente para reprodutibilidade estrita
np.random.seed(42)

def load_scores(filepath: Path):
    with open(filepath, "r", encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    return np.array([r["score"] for r in records], dtype=int), records

def run_bootstrap(scores_a, scores_b, n_iterations=10000, ci=95):
    n = len(scores_a)
    assert len(scores_b) == n, "Tamanhos das amostras devem ser iguais para pareamento."

    mean_a = np.mean(scores_a)
    mean_b = np.mean(scores_b)
    diff_observed = mean_a - mean_b

    boot_means_a = np.empty(n_iterations)
    boot_means_b = np.empty(n_iterations)
    boot_diffs = np.empty(n_iterations)

    for i in range(n_iterations):
        indices = np.random.randint(0, n, size=n)
        sample_a = scores_a[indices]
        sample_b = scores_b[indices]

        m_a = np.mean(sample_a)
        m_b = np.mean(sample_b)

        boot_means_a[i] = m_a
        boot_means_b[i] = m_b
        boot_diffs[i] = m_a - m_b

    alpha = (100 - ci) / 2.0
    ci_a_lower = np.percentile(boot_means_a, alpha)
    ci_a_upper = np.percentile(boot_means_a, 100 - alpha)

    ci_b_lower = np.percentile(boot_means_b, alpha)
    ci_b_upper = np.percentile(boot_means_b, 100 - alpha)

    ci_diff_lower = np.percentile(boot_diffs, alpha)
    ci_diff_upper = np.percentile(boot_diffs, 100 - alpha)

    # p-valor bilateral sob hipótese nula de diferença nula
    # P(diff <= 0) se diff_observed > 0
    p_value = np.mean(boot_diffs <= 0) * 2
    p_value = min(max(p_value, 1.0 / n_iterations), 1.0)

    return {
        "n_samples": n,
        "n_iterations": n_iterations,
        "confidence_level": ci,
        "prompt_a": {
            "name": "Prompt A (Baseline)",
            "mean": float(mean_a),
            "std_error": float(np.std(boot_means_a)),
            "ci_lower": float(ci_a_lower),
            "ci_upper": float(ci_a_upper)
        },
        "prompt_b": {
            "name": "Prompt B (Otimizado)",
            "mean": float(mean_b),
            "std_error": float(np.std(boot_means_b)),
            "ci_lower": float(ci_b_lower),
            "ci_upper": float(ci_b_upper)
        },
        "difference": {
            "observed_diff": float(diff_observed),
            "ci_lower": float(ci_diff_lower),
            "ci_upper": float(ci_diff_upper),
            "p_value_approx": float(p_value),
            "is_statistically_significant": bool(ci_diff_lower > 0 or ci_diff_upper < 0)
        }
    }


def main():
    base_dir = Path("notas_bootstrap")
    file_a = base_dir / "notas_prompt_A.jsonl"
    file_b = base_dir / "notas_prompt_B.jsonl"

    if not file_a.exists() or not file_b.exists():
        raise FileNotFoundError("Arquivos de notas não encontrados em notas_bootstrap/")

    scores_a, recs_a = load_scores(file_a)
    scores_b, recs_b = load_scores(file_b)

    results = run_bootstrap(scores_a, scores_b, n_iterations=10000, ci=95)

    out_json = base_dir / "bootstrap_results.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print("================================================================================")
    print(" RESULTADOS DO BOOTSTRAP (10.000 REAMOSTRAGENS - SEM CUSTO DE TOKENS)")
    print("================================================================================")
    print(f"Tamanho da Amostra Teste: N = {results['n_samples']} itens")
    print(f"Prompt A (Baseline):  {results['prompt_a']['mean']*100:.1f}% "
          f"[IC 95%: {results['prompt_a']['ci_lower']*100:.1f}% - {results['prompt_a']['ci_upper']*100:.1f}%]")
    print(f"Prompt B (Otimizado): {results['prompt_b']['mean']*100:.1f}% "
          f"[IC 95%: {results['prompt_b']['ci_lower']*100:.1f}% - {results['prompt_b']['ci_upper']*100:.1f}%]")
    print("--------------------------------------------------------------------------------")
    print(f"Diferença Observada (A - B): {results['difference']['observed_diff']*100:.1f} p.p.")
    print(f"IC 95% da Diferença: [{results['difference']['ci_lower']*100:.1f} p.p. - {results['difference']['ci_upper']*100:.1f} p.p.]")
    print(f"Estatisticamente Significativo: {results['difference']['is_statistically_significant']}")
    print(f"Resultados persistidos em: {out_json}")
    print("================================================================================")


if __name__ == "__main__":
    main()
