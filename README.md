# Otimizador de Divisões e Simulador de Batalhas — HOI4

Sistema de apoio à decisão e otimização de templates de divisão para **Hearts of Iron IV**, combinando extração de atributos reais dos arquivos do jogo, simulação de combate, classificação com **XGBoost** e interface web no estilo do *Division Designer*.

---

## Arquitetura do Projeto

```text
Hoi4_Battle_Simulator/
├── dataset/
│   ├── GerarStatus.py              # Extrai stats reais (Níveis I, II e III) dos arquivos do HOI4
│   ├── status_base_hoi4.csv        # Tabela de batalhões de combate e companhias de suporte
│   ├── Combate.py                  # Motor matemático de simulação de batalhas
│   ├── Gerar_Dataset.py            # Gera 25.000 batalhas balanceadas para treino
│   └── dataset_treinamento_ia.csv  # Dataset único usado pelos notebooks de análise e ML
├── data analysis/
│   ├── analise_exploratoria.ipynb  # Análise exploratória dos dados
│   └── check_data.py               # Verificação de conflitos e duplicados
├── desenvolvendo o modelo/
│   ├── KNN.ipynb / GridSearch_KNN.ipynb
│   ├── random_forest.ipynb / GridSearch_RandomForest.ipynb
│   ├── XGBClassifier.ipynb / GridSearch_XGBClassifier.ipynb
│   └── modelo_xgb.joblib           # Modelo XGBoost treinado + ordem das 24 features
├── backend/
│   ├── batalhoes.py                # Regras de cálculo de divisão, terreno efetivo e custo IC
│   ├── prever.py                   # Inferência unitária e em lote (predict_proba)
│   ├── otimizador.py               # Busca a divisão mais eficaz e a de melhor custo-benefício
│   └── api.py                      # API FastAPI + servidor estático do front-end
├── web/
│   ├── index.html                  # Interface estilo HOI4 Division Designer
│   ├── script.js                   # Integração com /api/otimizar
│   ├── style.css                   # Tema escuro e grade 5x5 + coluna de suporte
│   └── img/                        # Imagens de terreno e fundo
├── tests/
│   └── test_projeto.py             # Testes automatizados (stats, simulador, ML, otimizador e API)
└── requirements.txt
```

---

## Unidades e Mecânicas Modeladas (Dados Oficiais do HOI4)

* **Batalhões de Combate (9 unidades, grade 5×5, largura máxima 40):**
  `Infantaria`, `Infantaria Motorizada`, `Alpinistas` (+20% Colina, +35% Montanha), `Fuzileiros` (+30% Pântano e Rios), `Artilharia` (+10% Forte), `Antitanque` (+10% Forte, alto piercing), `Tanque Leve`, `Tanque Médio` e `Tanque Pesado` (+10% Forte, alta blindagem).
* **Companhias de Suporte (5 unidades, largura 0, máx. 1 de cada):**
  `Engenharia` (+10% ataque a fortes), `Artilharia de Suporte`, `Antiaérea de Suporte` (reduz até 75% do CAS inimigo), `Antitanque de Suporte` (piercing 51) e `Reconhecimento`.
* **Todos os 8 Terrenos Terrestres Oficiais (`common/terrain/00_terrain.txt`):**
  `Planície` (0%, máx. forte 5), `Deserto` (0%, atrito 15%, máx. forte 4), `Floresta` (-15%, máx. forte 4), `Colina` (-25%, máx. forte 5), `Urbano` (-30%, máx. forte 5), `Selva` (-30%, atrito 20%, máx. forte 3), `Pântano` (-40%, atrito 35%, máx. forte 3) e `Montanha` (-50%, atrito 30%, máx. forte 4).
* **Mecânicas de Combate (`00_defines.lua`):**
  `Fortificações` (limite natural por terreno + opção avançada até 10), `Múltiplas Direções de Ataque` (-1 forte efetivo por direção extra), `Rio Pequeno` (-30%) e `Rio Grande` (-60%), `Barra de Planejamento` (0% a +30% ataque e breakthrough), `Entrincheiramento Inimigo` (0–25), `Superioridade Aérea (Ar Verde/Amarelo/Vermelho)`, `CAS Aliado e Inimigo`, `Logística/Suprimento` (30%–100%), `Orçamento Industrial (IC)`, **Divisão Inimiga Personalizada** e **Simulador Manual (1×1)**.

---

## Como Instalar e Rodar

### 1. Instalar dependências
```bash
pip install -r requirements.txt
```

### 2. Iniciar a aplicação web + API
Na raiz do repositório:
```bash
uvicorn backend.api:app --reload

ou

python -m uvicorn backend.api:app --reload
```
Acesse no navegador: **http://127.0.0.1:8000**  
Documentação interativa da API (Swagger): **http://127.0.0.1:8000/docs**

### 3. Rodar os testes automatizados
```bash
python -m unittest discover -s tests -v
```

---

## Como Reproduzir o Pipeline de Dados e Modelo (Opcional)

1. **Extrair stats do HOI4** (requer o jogo instalado; o CSV já vem versionado):
   ```bash
   python dataset/GerarStatus.py
   ```
2. **Gerar o dataset sintético** (`dataset/dataset_treinamento_ia.csv`):
   ```bash
   python -m dataset.Gerar_Dataset
   ```
3. **Treinar e avaliar o XGBoost:** execute o notebook `desenvolvendo o modelo/XGBClassifier.ipynb` para gerar `desenvolvendo o modelo/modelo_xgb.joblib`.
