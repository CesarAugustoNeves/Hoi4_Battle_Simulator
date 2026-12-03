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
    "alpinistas": ("Alpinistas", "Força especial com alta organização e bônus de ataque em colinas (+20%) e montanhas (+35%)."),
    "fuzileiros": ("Fuzileiros", "Força especial com alta organização e bônus de ataque em pântanos (+30%)."),
    "artilharia": ("Artilharia", "Muito dano contra infantaria e +10% contra fortes, mas não tem organização própria."),
    "antitanque": ("Antitanque", "Especializado em furar blindagem e +10% contra fortes. Pouca utilidade contra infantaria."),
    "tanque_leve": ("Tanque Leve", "Blindado ágil e mais barato para romper linhas, mas com pouca organização."),
    "tanque_pesado": ("Tanque Pesado", "Blindagem altíssima, ótimo breakthrough e +10% contra fortes, mas caro e penalizado em terrenos difíceis."),
}

STATS = ["largura", "soft_attack", "hard_attack", "defense", "breakthrough", "org", "armor", "piercing", "hardness", "custo_ic"]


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
        batalhoes[chave]["ataque_forte"] = float(linha["ataque_forte"])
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
        "custo_ic": soma("custo_ic"),
    }


def terreno_efetivo(composicao, terreno, fort_level=0):
    """
    Modificador de terreno (e de ataque a fortes, quando fort_level > 0) de uma divisão.

    O Combate.py aplica um único modificador à divisão inteira. No jogo, cada tipo de
    batalhão tem penalidade/bônus próprio por terreno (ex.: alpinistas +35% na montanha,
    tanque pesado -40% na floresta) e contra fortes (ex.: artilharia e tanque pesado +10%).
    Aqui combinamos o modificador base do terreno com a média ponderada dos modificadores
    dos batalhões da divisão.
    """
    peso_total = 0.0
    peso_com_modificador = 0.0
    for tipo, qtd in composicao.items():
        if qtd <= 0:
            continue
        b = BATALHOES[tipo]
        ataque = qtd * (b["soft_attack"] * 0.8 + b["hard_attack"] * 0.2)   # mesmo peso do Combate.py
        mod_terreno = 1 + b["ataque_terreno"][terreno]
        mod_forte = (1 + b["ataque_forte"]) if fort_level > 0 else 1.0
        peso_total += ataque
        peso_com_modificador += ataque * mod_terreno * mod_forte
    fator = peso_com_modificador / peso_total if peso_total > 0 else 1.0
    return TERRENOS[terreno] * fator


# Teste rápido: mostra a tabela e um exemplo quando este arquivo é executado diretamente
if __name__ == "__main__":
    print(f"{'Batalhão':<15}" + "".join(f"{s:>13}" for s in STATS))
    for b in BATALHOES.values():
        print(f"{b['nome']:<15}" + "".join(f"{b[s]:>13g}" for s in STATS))
    print("\nAtaque por terreno e contra fortes (vindo do jogo):")
    for b in BATALHOES.values():
        terrenos_str = "  ".join(f"{t}: {v:+.0%}" for t, v in b["ataque_terreno"].items())
        print(f"   {b['nome']:<15}{terrenos_str}  forte: {b['ataque_forte']:+.0%}")

    exemplo = {"infantaria": 6, "tanque_pesado": 4}
    print(f"\nExemplo: {exemplo}")
    print("   stats:", {k: round(v, 2) for k, v in stats_divisao(exemplo).items()})
    print("   terreno efetivo (sem forte):", {t: round(terreno_efetivo(exemplo, t), 3) for t in TERRENOS})
    print("   terreno efetivo (com forte):", {t: round(terreno_efetivo(exemplo, t, fort_level=3), 3) for t in TERRENOS})
