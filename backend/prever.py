"""
Função de previsão do Otimizador de Divisões — HOI4.

Carrega o modelo treinado no XGBClassifier.ipynb (modelo_xgb.joblib) e devolve
a chance de vitória do atacante para cenários com as 24 features do modelo
(previsão unitária e em lote).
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
FEATURES = pacote["features"]   # as 24 colunas, na ordem usada no treino
INDICE_VITORIA = list(modelo.classes_).index(1)


def prever(cenario):
    """
    Recebe um dicionário com as 24 features de uma batalha e devolve a
    probabilidade de vitória do atacante, entre 0 e 1.
    """
    return prever_lote([cenario])[0]


def prever_lote(cenarios):
    """
    Recebe uma lista de cenários (dicionários com as 24 features) e devolve
    uma lista com a probabilidade de vitória do atacante para cada um.
    Avaliar em lote é dezenas de vezes mais rápido do que chamar prever() em loop.
    """
    if not cenarios:
        return []

    primeira = cenarios[0]
    faltando = [coluna for coluna in FEATURES if coluna not in primeira]
    if faltando:
        raise ValueError(f"Faltam as colunas: {faltando}")

    dados = pd.DataFrame(cenarios)[FEATURES]
    probs = modelo.predict_proba(dados)[:, INDICE_VITORIA]
    return [float(p) for p in probs]


# Teste rápido: roda só quando este arquivo é executado diretamente
if __name__ == "__main__":
    # Exemplo de cenário completo com as 24 features
    exemplo = {
        "atk_soft_attack": 176, "atk_hard_attack": 57, "atk_breakthrough": 75.35,
        "atk_org": 23.85, "atk_armor": 6.69, "atk_piercing": 45.0, "atk_hardness": 0.08,
        "atk_air_attack": 15.2, "atk_supply": 0.56, "atk_planning": 0.20,
        "def_defense": 110, "def_soft_attack": 86, "def_hard_attack": 191,
        "def_org": 13.75, "def_armor": 35.0, "def_hardness": 0.44, "def_piercing": 45.6,
        "def_entrenchment": 12, "def_supply": 0.93,
        "terrain_mod": 0.75, "fort_level": 0, "air_superiority": 0.0,
        "cas_support": 0, "def_cas_support": 1,
    }
    print(f"Chance de vitória: {prever(exemplo) * 100:.2f}%")
