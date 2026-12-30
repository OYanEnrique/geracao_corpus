"""Executa a reamostragem Bootstrap pareada lendo os arquivos de notas salvos
(notas_bootstrap/notas_gerador_A.jsonl e notas_bootstrap/notas_gerador_B.jsonl)
sem efetuar qualquer chamada à LLM.
"""
import json
import numpy as np
from pathlib import Path

np.random.seed(42)

def load_generator_scores(file_path: Path):
    with open(file_path, "r", encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    scores = np.array([r["score"] for r in records], dtype=int)
    return scores, records

def run_bootstrap_generators(scores_a, scores_b, n_iterations=10000, ci=95):
    n = len(scores_a)
    assert len(scores_b) == n, "Tamanhos devem ser iguais para pareamento sobre as mesmas evidências."

    mean_a = np.mean(scores_a)
    mean_b = np.mean(scores_b)
    diff_observed = mean_b - mean_a  # Ganho do B sobre o A

    boot_means_a = np.empty(n_iterations)
    boot_means_b = np.empty(n_iterations)
    boot_diffs = np.empty(n_iterations)

    for i in range(n_iterations):
        idx = np.random.randint(0, n, size=n)
        s_a = scores_a[idx]
        s_b = scores_b[idx]

        m_a = np.mean(s_a)
        m_b = np.mean(s_b)

        boot_means_a[i] = m_a
        boot_means_b[i] = m_b
        boot_diffs[i] = m_b - m_a

    alpha = (100 - ci) / 2.0
    ci_a = (np.percentile(boot_means_a, alpha), np.percentile(boot_means_a, 100 - alpha))
    ci_b = (np.percentile(boot_means_b, alpha), np.percentile(boot_means_b, 100 - alpha))
    ci_diff = (np.percentile(boot_diffs, alpha), np.percentile(boot_diffs, 100 - alpha))

    # p-valor para H0: ganho <= 0
    p_value = np.mean(boot_diffs <= 0)

    return {
        "n_samples": n,
        "n_iterations": n_iterations,
        "confidence_level": ci,
        "gerador_a": {
            "name": "Gerador A (Baseline)",
            "approved": int(np.sum(scores_a)),
            "mean": float(mean_a),
            "std_error": float(np.std(boot_means_a)),
            "ci_lower": float(ci_a[0]),
            "ci_upper": float(ci_a[1])
        },
        "gerador_b": {
            "name": "Gerador B (Estruturado)",
            "approved": int(np.sum(scores_b)),
            "mean": float(mean_b),
            "std_error": float(np.std(boot_means_b)),
            "ci_lower": float(ci_b[0]),
            "ci_upper": float(ci_b[1])
        },
        "comparison": {
            "gain_b_over_a_pp": float(diff_observed * 100),
            "ci_diff_lower_pp": float(ci_diff[0] * 100),
            "ci_diff_upper_pp": float(ci_diff[1] * 100),
            "p_value": float(p_value),
            "is_statistically_significant": bool(ci_diff[0] > 0)
        }
    }


def main():
    base_dir = Path("notas_bootstrap")
    file_a = base_dir / "notas_gerador_A.jsonl"
    file_b = base_dir / "notas_gerador_B.jsonl"

    scores_a, recs_a = load_generator_scores(file_a)
    scores_b, recs_b = load_generator_scores(file_b)

    results = run_bootstrap_generators(scores_a, scores_b, n_iterations=10000, ci=95)

    out_file = base_dir / "bootstrap_geradores_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)

    print("================================================================================")
    print(" RESULTADO DO BOOTSTRAP DOS GERADORES (10.000 REAMOSTRAGENS - ZERO TOKENS)")
    print("================================================================================")
    print(f"Evidências de Teste Avaliadas: N = {results['n_samples']}")
    print(f"Gerador A (Baseline):    {results['gerador_a']['mean']*100:.1f}% "
          f"({results['gerador_a']['approved']}/{results['n_samples']}) "
          f"[IC 95%: {results['gerador_a']['ci_lower']*100:.1f}% - {results['gerador_a']['ci_upper']*100:.1f}%]")
    print(f"Gerador B (Estruturado): {results['gerador_b']['mean']*100:.1f}% "
          f"({results['gerador_b']['approved']}/{results['n_samples']}) "
          f"[IC 95%: {results['gerador_b']['ci_lower']*100:.1f}% - {results['gerador_b']['ci_upper']*100:.1f}%]")
    print("--------------------------------------------------------------------------------")
    print(f"Ganho Observado do Gerador B: +{results['comparison']['gain_b_over_a_pp']:.1f} p.p.")
    print(f"IC 95% do Ganho: [+{results['comparison']['ci_diff_lower_pp']:.1f} p.p. a +{results['comparison']['ci_diff_upper_pp']:.1f} p.p.]")
    print(f"P-valor (B <= A): {results['comparison']['p_value']:.4f}")
    print(f"Significativo a 95%: {results['comparison']['is_statistically_significant']}")
    print(f"Arquivo salvo: {out_file}")
    print("================================================================================")


if __name__ == "__main__":
    main()
