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
MAX_SUPORTE = 5        # a coluna de suporte do site tem 5 slots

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
    "tanque_medio": ("Tanque Médio", "O blindado mais versátil do jogo: alto ataque, ótimo breakthrough, boa blindagem e custo equilibrado."),
    "tanque_pesado": ("Tanque Pesado", "Blindagem altíssima, ótimo breakthrough e +10% contra fortes, mas caro e penalizado em terrenos difíceis."),
    "engenharia": ("Companhia de Engenharia", "Suporte (largura 0) que adiciona defesa, organização razoável e +10% de ataque contra fortes para a divisão."),
    "artilharia_suporte": ("Companhia de Artilharia", "Suporte (largura 0) barato que adiciona bom soft attack sem ocupar espaço na grade de combate."),
    "antiaerea_suporte": ("Companhia Antiaérea", "Suporte (largura 0) que oferece piercing elevado (25) e defesa contra ataques aéreos."),
}

STATS = ["largura", "soft_attack", "hard_attack", "defense", "breakthrough", "org", "armor", "piercing", "hardness", "air_attack", "custo_ic"]


def carregar_batalhoes():
    """Junta os textos com os stats extraídos do jogo."""
    tabela = pd.read_csv(CAMINHO_STATUS).set_index("batalhao")
    batalhoes = {}
    for chave, (nome, descricao) in TEXTOS.items():
        linha = tabela.loc[chave]
        batalhoes[chave] = {
            "nome": nome,
            "descricao": descricao,
            "tipo": str(linha["tipo"]),
        }
        batalhoes[chave].update({stat: float(linha[stat]) for stat in STATS})
        # penalidade/bônus de ataque deste batalhão em cada terreno (ex.: -0.2 = -20%), vinda do jogo
        batalhoes[chave]["ataque_terreno"] = {t: float(linha[f"ataque_{t}"]) for t in TERRENOS}
        batalhoes[chave]["ataque_forte"] = float(linha["ataque_forte"])
    return batalhoes


BATALHOES = carregar_batalhoes()
BATALHOES_COMBATE = {k: v for k, v in BATALHOES.items() if v["tipo"] == "combate"}
COMPANHIAS_SUPORTE = {k: v for k, v in BATALHOES.items() if v["tipo"] == "suporte"}


def stats_divisao(composicao):
    """
    Calcula os stats de uma divisão a partir dos batalhões de combate e companhias de suporte.
    composicao: dicionário {tipo: quantidade}, ex.: {"infantaria": 7, "artilharia": 2, "engenharia": 1}

    Regras (simplificação fiel das regras do jogo):
      - ataques, defesa, breakthrough e custo_ic: SOMA de todas as unidades
      - organização: MÉDIA de todas as unidades (combate + suporte)
      - hardness: MÉDIA apenas dos batalhões de combate (suporte não dilui hardness no HOI4)
      - blindagem e piercing: 40% do MAIOR valor + 60% da MÉDIA
    """
    unidades = [(BATALHOES[tipo], qtd) for tipo, qtd in composicao.items() if qtd > 0]
    combate = [(b, qtd) for b, qtd in unidades if b["tipo"] == "combate"]
    suporte = [(b, qtd) for b, qtd in unidades if b["tipo"] == "suporte"]

    total_combate = sum(qtd for _, qtd in combate)
    total_suporte = sum(qtd for _, qtd in suporte)
    total = total_combate + total_suporte

    if total_combate == 0:
        raise ValueError("A divisão precisa ter pelo menos um batalhão de combate.")
    if any(qtd > 1 for _, qtd in suporte):
        raise ValueError("Cada companhia de suporte pode entrar no máximo 1 vez na divisão.")

    def soma(stat, lista=unidades):
        return sum(b[stat] * qtd for b, qtd in lista)

    def media(stat, lista=unidades, denom=total):
        return soma(stat, lista) / denom

    def maior(stat):
        return max(b[stat] for b, _ in unidades)

    return {
        "largura": int(soma("largura")),
        "batalhoes": total_combate,
        "suportes": total_suporte,
        "soft_attack": soma("soft_attack"),
        "hard_attack": soma("hard_attack"),
        "defense": soma("defense"),
        "breakthrough": soma("breakthrough"),
        "org": media("org"),
        "hardness": media("hardness", combate, total_combate),
        "armor": 0.4 * maior("armor") + 0.6 * media("armor"),
        "piercing": 0.4 * maior("piercing") + 0.6 * media("piercing"),
        "air_attack": soma("air_attack"),
        "custo_ic": soma("custo_ic"),
    }


def terreno_efetivo(composicao, terreno, fort_level=0):
    """
    Modificador de terreno (e de ataque a fortes, quando fort_level > 0) de uma divisão.

    O Combate.py aplica um único modificador à divisão inteira. No jogo, cada batalhão de
    combate tem penalidade/bônus próprio por terreno (ex.: alpinistas +35% na montanha,
    tanque pesado -40% na floresta) e contra fortes (ex.: artilharia e tanque pesado +10%),
    enquanto a companhia de engenharia concede bônus de ataque a fortes (+10%) para a divisão.
    """
    peso_total = 0.0
    peso_com_modificador = 0.0
    for tipo, qtd in composicao.items():
        if qtd <= 0:
            continue
        b = BATALHOES[tipo]
        if b["tipo"] != "combate":
            continue
        ataque = qtd * (b["soft_attack"] * 0.8 + b["hard_attack"] * 0.2)   # mesmo peso do Combate.py
        mod_terreno = 1 + b["ataque_terreno"][terreno]
        mod_forte = (1 + b["ataque_forte"]) if fort_level > 0 else 1.0
        peso_total += ataque
        peso_com_modificador += ataque * mod_terreno * mod_forte
    fator = peso_com_modificador / peso_total if peso_total > 0 else 1.0

    # No HOI4, Companhia de Engenharia dá bônus de ataque contra fortes para a divisão inteira
    if fort_level > 0 and composicao.get("engenharia", 0) > 0:
        fator *= 1 + BATALHOES["engenharia"]["ataque_forte"]

    return TERRENOS[terreno] * fator


# Teste rápido: mostra a tabela e um exemplo quando este arquivo é executado diretamente
if __name__ == "__main__":
    print(f"{'Unidade':<24}" + "".join(f"{s:>12}" for s in STATS))
    for b in BATALHOES.values():
        print(f"{b['nome']:<24}" + "".join(f"{b[s]:>12g}" for s in STATS))
    print("\nAtaque por terreno e contra fortes (vindo do jogo):")
    for b in BATALHOES.values():
        terrenos_str = "  ".join(f"{t}: {v:+.0%}" for t, v in b["ataque_terreno"].items())
        print(f"   {b['nome']:<24}{terrenos_str}  forte: {b['ataque_forte']:+.0%}")

    exemplo = {"infantaria": 6, "tanque_pesado": 4, "engenharia": 1, "artilharia_suporte": 1}
    print(f"\nExemplo: {exemplo}")
    print("   stats:", {k: round(v, 2) for k, v in stats_divisao(exemplo).items()})
    print("   terreno efetivo (sem forte):", {t: round(terreno_efetivo(exemplo, t), 3) for t in TERRENOS})
    print("   terreno efetivo (com forte):", {t: round(terreno_efetivo(exemplo, t, fort_level=3), 3) for t in TERRENOS})
