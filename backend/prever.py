"""
Função de previsão do HOI4 Division Optimizer.

Carrega o modelo treinado no XGBClassifier.ipynb (modelo_xgb.joblib) e devolve
a chance de vitória do atacante para UM cenário já com as 17 features.
"""

from pathlib import Path

import joblib
import pandas as pd

# Caminho do modelo, montado a partir da pasta deste arquivo (funciona em qualquer PC)
PASTA_PROJETO = Path(__file__).resolve().parent.parent
CAMINHO_MODELO = PASTA_PROJETO / "desenvolvendo o modelo" / "modelo_xgb.joblib"

# Carrega o modelo uma única vez, quando o arquivo é importado
pacote = joblib.load(CAMINHO_MODELO)
modelo = pacote["modelo"]
FEATURES = pacote["features"]   # as 17 colunas, na ordem usada no treino


def prever(cenario):
    """
    Recebe um dicionário com as 17 features de uma batalha e devolve a
    probabilidade de vitória do atacante, entre 0 e 1.
    """
    faltando = [coluna for coluna in FEATURES if coluna not in cenario]
    if faltando:
        raise ValueError(f"Faltam as colunas: {faltando}")

    # Monta uma tabela de 1 linha com as colunas na MESMA ordem do treino
    dados = pd.DataFrame([cenario])[FEATURES]

    # predict_proba devolve [chance de derrota, chance de vitória]; pegamos a vitória
    return float(modelo.predict_proba(dados)[0, 1])


# Teste rápido: roda só quando este arquivo é executado diretamente
if __name__ == "__main__":
    # Primeira batalha do conjunto de teste (no notebook: 95.30% de chance de vitória)
    exemplo = {
        "atk_soft_attack": 149, "atk_hard_attack": 44, "atk_breakthrough": 386,
        "atk_org": 46, "atk_armor": 112, "atk_hardness": 0.79, "atk_supply": 0.77,
        "def_defense": 282, "def_soft_attack": 417, "def_hard_attack": 180,
        "def_org": 47, "def_piercing": 104, "def_entrenchment": 5, "def_supply": 0.46,
        "terrain_mod": 0.9, "fort_level": 2, "cas_support": 0,
    }
    print(f"Chance de vitória: {prever(exemplo) * 100:.2f}%")
