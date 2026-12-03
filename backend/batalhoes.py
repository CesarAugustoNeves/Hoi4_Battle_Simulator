"""
Batalhões do HOI4 Division Optimizer.

1. A TABELA: quanto cada tipo de batalhão contribui para os stats de uma divisão.
   Os stats vêm de dataset/status_base_hoi4.csv, extraídos dos arquivos do jogo pelo
   dataset/GerarStatus.py (equipamento do início do jogo, 1936).

2. AS CONTAS: como uma divisão (ex.: 7 infantaria + 2 artilharia) vira os stats
   que o modelo entende. São usadas em dois lugares, sempre do mesmo jeito:
     - no dataset/Gerar_Dataset.py, para gerar as batalhas de treino;
     - no backend, para calcular a divisão que o usuário monta no site.

Os nomes dos stats são os mesmos usados no dataset (soft_attack, org, ...).
"""

from pathlib import Path

import pandas as pd

CAMINHO_STATUS = Path(__file__).resolve().parent.parent / "dataset" / "status_base_hoi4.csv"

# Limites "físicos" da divisão
LARGURA_MAXIMA = 40    # largura de combate máxima de uma divisão
MAX_BATALHOES = 25     # a grade de regimentos do site tem 5 x 5 slots

# Modificador de ataque de cada terreno do site, para qualquer unidade
TERRENOS = {"planicie": 1.0, "floresta": 0.9, "colina": 0.8, "montanha": 0.6, "pantano": 0.4}

# Textos para o site (o que não vem do jogo)
TEXTOS = {
    "infantaria": ("Infantaria", "Barata e resistente. É a principal fonte de organização da divisão."),
    "artilharia": ("Artilharia", "Muito dano contra infantaria, mas não tem organização própria."),
    "tanque_leve": ("Tanque Leve", "Blindado e bom para romper linhas, mas com pouca organização."),
    "antitanque": ("Antitanque", "Especializado em furar blindagem. Pouca utilidade contra infantaria."),
}

STATS = ["largura", "soft_attack", "hard_attack", "defense", "breakthrough", "org", "armor", "piercing", "hardness"]


def carregar_batalhoes():
    """Junta os textos com os stats extraídos do jogo."""
    tabela = pd.read_csv(CAMINHO_STATUS).set_index("batalhao")
    batalhoes = {}
    for chave, (nome, descricao) in TEXTOS.items():
        linha = tabela.loc[chave]
        batalhoes[chave] = {"nome": nome, "descricao": descricao}
        batalhoes[chave].update({stat: float(linha[stat]) for stat in STATS})
        # penalidade/bônus de ataque deste batalhão em cada terreno (ex.: -0.2 = -20%), vinda do jogo
        batalhoes[chave]["ataque_terreno"] = {t: float(linha[f"ataque_{t}"]) for t in TERRENOS}
    return batalhoes


BATALHOES = carregar_batalhoes()


def stats_divisao(composicao):
    """
    Calcula os stats de uma divisão a partir dos batalhões que ela tem.
    composicao: dicionário {tipo: quantidade}, ex.: {"infantaria": 7, "artilharia": 2}

    Regras (simplificação das regras do jogo):
      - ataques, defesa e breakthrough: SOMA dos batalhões
      - organização e hardness: MÉDIA dos batalhões
      - blindagem e piercing: 40% do MAIOR valor + 60% da MÉDIA
    """
    batalhoes = [(BATALHOES[tipo], qtd) for tipo, qtd in composicao.items() if qtd > 0]
    total = sum(qtd for _, qtd in batalhoes)
    if total == 0:
        raise ValueError("A divisão precisa ter pelo menos um batalhão.")

    def soma(stat):
        return sum(b[stat] * qtd for b, qtd in batalhoes)

    def media(stat):
        return soma(stat) / total

    def maior(stat):
        return max(b[stat] for b, _ in batalhoes)

    return {
        "largura": int(soma("largura")),
        "batalhoes": total,
        "soft_attack": soma("soft_attack"),
        "hard_attack": soma("hard_attack"),
        "defense": soma("defense"),
        "breakthrough": soma("breakthrough"),
        "org": media("org"),
        "hardness": media("hardness"),
        "armor": 0.4 * maior("armor") + 0.6 * media("armor"),
        "piercing": 0.4 * maior("piercing") + 0.6 * media("piercing"),
    }


def terreno_efetivo(composicao, terreno):
    """
    Modificador de terreno de uma divisão específica.

    O Combate.py aplica o mesmo modificador de terreno à divisão inteira. No jogo, cada tipo
    de batalhão tem uma penalidade própria (ex.: tanque leve -20% de ataque na floresta).
    Aqui combinamos as duas coisas: o modificador do terreno vezes a média das penalidades
    de cada batalhão, ponderada pelo ataque que cada um contribui.
    """
    peso_total = 0.0
    peso_com_penalidade = 0.0
    for tipo, qtd in composicao.items():
        if qtd <= 0:
            continue
        b = BATALHOES[tipo]
        ataque = qtd * (b["soft_attack"] * 0.8 + b["hard_attack"] * 0.2)   # mesmo peso do Combate.py
        peso_total += ataque
        peso_com_penalidade += ataque * (1 + b["ataque_terreno"][terreno])
    fator = peso_com_penalidade / peso_total if peso_total > 0 else 1.0
    return TERRENOS[terreno] * fator


# Teste rápido: mostra a tabela e um exemplo quando este arquivo é executado diretamente
if __name__ == "__main__":
    print(f"{'Batalhão':<14}" + "".join(f"{s:>13}" for s in STATS))
    for b in BATALHOES.values():
        print(f"{b['nome']:<14}" + "".join(f"{b[s]:>13g}" for s in STATS))
    print("\nAtaque por terreno (vindo do jogo):")
    for b in BATALHOES.values():
        print(f"   {b['nome']:<14}" + "  ".join(f"{t}: {v:+.0%}" for t, v in b["ataque_terreno"].items()))

    exemplo = {"infantaria": 6, "tanque_leve": 4}
    print(f"\nExemplo: {exemplo}")
    print("   stats:", {k: round(v, 2) for k, v in stats_divisao(exemplo).items()})
    print("   terreno efetivo:", {t: round(terreno_efetivo(exemplo, t), 3) for t in TERRENOS})
