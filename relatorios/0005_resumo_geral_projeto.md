# Resumo Geral do Projeto — Geração de Corpus e Avaliação para RAG Histórico Verificável

---

# Slide 1: Estruturação Profissional e Balanceamento do Corpus
- **Tópico:** Organização modular em `src/` e geração balanceada de 80 perguntas
- **O que foi feito:**
  - Separação do código em módulos profissionais (`src/preparation/`, `src/extraction/`, `src/generation/`, `src/evaluation/`, `src/utils/`).
  - Ajuste do chunking para evitar respostas que repetem o enunciado da pergunta.
  - Geração balanceada de 10 perguntas por categoria (8 categorias no total = 80 itens) seguindo as regras da pasta `contexto/`.
- **Resultado obtido:**
  - Projeto estruturado e reproduzível, com estatísticas e percentuais por categoria (12,5% cada) registrados em log e relatório.

---

# Slide 2: Comitês Multi-Modelo, Votação e Filtro Anti-Tautologia
- **Tópico:** Sistema de comitês na geração e na auditoria
- **O que foi feito:**
  - Integração de 3 modelos maiores no **Comitê de Geração** e 3 modelos menores no **Comitê Auditor** (via Groq e OpenRouter).
  - Implementação de votação colegiada na geração e na auditoria (maioria $\ge 2/3$).
  - Inclusão de verificação mecânica e por auditoria para rejeitar respostas tautológicas (que repetem a pergunta), mantendo o loop até atingir 80 perguntas válidas (10 por categoria).
- **Resultado obtido:**
  - Benchmark Gold balanceado de 80 itens válidos com trilha de votação e rejeição ativa de tautologias.

---

# Slide 3: Generalização do Pipeline e Teste no Corpus 2 (Inglês $\rightarrow$ pt-BR)
- **Tópico:** Arquitetura agnóstica a corpus e suporte multilíngue
- **O que foi feito:**
  - Remoção de qualquer adaptação específica ao Corpus 1 ou Corpus 2 no código, tornando o pipeline 100% generalista.
  - Execução completa do pipeline no **Corpus 2** (57 discursos presidenciais dos EUA em inglês), gerando perguntas e respostas obrigatoriamente em **pt-BR**.
- **Resultado obtido:**
  - 80 pares QA Gold em pt-BR gerados e auditados a partir de documentos em inglês (taxa de aprovação de 84,2%, 15 descartes por tautologia filtrados).

---

# Slide 4: Investigação de Erros e Desacoplamento de Relatórios
- **Tópico:** Redução de falhas na geração e remoção de templates rígidos
- **O que foi feito:**
  - Investigação das causas de perguntas/respostas erradas (identificando tautologia e extrapolação externa como principais fontes de erro) e ajuste dos prompts.
  - Remoção do gerador rígido `report_generator.py`, passando os relatórios a cobrir estritamente a etapa atual em Markdown.
- **Resultado obtido:**
  - Pipeline mais enxuto e prompts calibrados com menor incidência de respostas espelhadas.

---

# Slide 5: Separação Treino/Teste, Avaliação de Prompts Geradores e Bootstrap
- **Tópico:** Validação científica de prompts sem custo repetido de LLM
- **O que foi feito:**
  - Particionamento por documento (~30% Treino / ~70% Teste intocado) no Corpus 1 e no Corpus 2.
  - Uso dos documentos de Treino para calibrar o **Prompt B (Estruturado)** contra o **Prompt A (Baseline)**.
  - Execução única de ambos os geradores nos documentos de Teste, auditoria por 4 critérios eliminatórios e gravação das notas (`0` ou `1`) em `notas_bootstrap/`.
  - Execução de **Bootstrap (10.000 reamostragens)** offline sobre os arquivos de notas salvos.
- **Resultado obtido:**
  - **Corpus 1:** Gerador B atingiu **80,0%** contra **56,0%** do Baseline (+24,0 p.p., $p = 0,0497$).
  - **Corpus 2 (evidências reais):** Gerador B atingiu **92,0%** contra **76,0%** do Baseline (+16,0 p.p., 0% de tautologia no B).

---

# Slide 6: Metadados Sequenciais, Capacidade de LLMs e Tamanhos de Chunk
- **Tópico:** Rastreabilidade de chunks e experimentos de porte de modelo e granularidade
- **O que foi feito:**
  - Adição de metadados sequenciais nos chunks (`chunk_index`, `total_chunks_in_doc`, `prev_chunk_id`, `next_chunk_id`, `is_sequential_to_prev`).
  - **Experimento 1 (Capacidade):** Avaliação cruzada de 3 modelos (`20B`, `27B`, `120B`) como geradores (Prompt B) e como juízes sobre 16 itens do Corpus 1, gerando datasets para revisão manual.
  - **Experimento 2 (Tamanhos de Chunk):** Teste de chunks de `800`, `1600` e `2800` caracteres para os 3 modelos.
  - Geração de 4 gráficos analíticos com IC 95% em `relatorios/figuras/`.
- **Resultado obtido:**
  - **Melhor Gerador:** `Qwen 3.8 27B` (**93,8%** de aprovação sob o juiz `120B`).
  - **Melhor Juiz:** `GPT-OSS 120B` (maior discernimento e menor taxa de falsos negativos).
  - **Melhor Chunk:** **800 caracteres** com `Qwen 3.8 27B` (**100,0%** de acerto).
