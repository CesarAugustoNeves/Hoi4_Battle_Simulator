"""
Batalhões do Otimizador de Divisões — HOI4.

1. A TABELA: quanto cada tipo de batalhão contribui para os stats de uma divisão.
   Os stats vêm de dataset/status_base_hoi4.csv, extraídos dos arquivos do jogo pelo
   dataset/GerarStatus.py (equipamentos dos 3 níveis oficiais: 1936, 1939/40 e 1942/43).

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

# Todos os 8 terrenos terrestres oficiais do HOI4 (penalidade base de ataque de common/terrain/00_terrain.txt)
# Guardamos o multiplicador base (1.0 + penalidade) para consulta e compatibilidade.
TERRENOS = {
    "planicie": 1.00,   #  0% (combat_width base 70)
    "deserto": 1.00,    #  0% (combat_width base 70, atrito 15%)
    "floresta": 0.85,   # -15% (combat_width base 60)
    "colina": 0.75,     # -25% (combat_width base 70)
    "urbano": 0.70,     # -30% (combat_width base 80)
    "selva": 0.70,      # -30% (combat_width base 60, atrito 20%)
    "pantano": 0.60,    # -40% (combat_width base 50, atrito 35%)
    "montanha": 0.50,   # -50% (combat_width base 50, atrito 30%)
}

# Metadados oficiais de cada terreno (common/terrain/00_terrain.txt)
# max_forte: limite base de bunker sem tecnologias de upgrade (teto absoluto com upgrades = 10)
MAX_FORTE_AVANCADO = 10

TERRENOS_INFO = {
    "planicie": {"nome": "Planície", "penalidade_ataque": 0.00, "largura_terreno": 70, "atrito": 0.00, "max_forte": 5},
    "deserto":  {"nome": "Deserto",  "penalidade_ataque": 0.00, "largura_terreno": 70, "atrito": 0.15, "max_forte": 4},
    "floresta": {"nome": "Floresta", "penalidade_ataque": -0.15, "largura_terreno": 60, "atrito": 0.00, "max_forte": 4},
    "colina":   {"nome": "Colina",   "penalidade_ataque": -0.25, "largura_terreno": 70, "atrito": 0.00, "max_forte": 5},
    "urbano":   {"nome": "Urbano",   "penalidade_ataque": -0.30, "largura_terreno": 80, "atrito": 0.00, "max_forte": 5},
    "selva":    {"nome": "Selva",    "penalidade_ataque": -0.30, "largura_terreno": 60, "atrito": 0.20, "max_forte": 3},
    "pantano":  {"nome": "Pântano",  "penalidade_ataque": -0.40, "largura_terreno": 50, "atrito": 0.35, "max_forte": 3},
    "montanha": {"nome": "Montanha", "penalidade_ataque": -0.50, "largura_terreno": 50, "atrito": 0.30, "max_forte": 4},
}

# Travessia de rios oficial do HOI4 (common/defines/00_defines.lua)
RIOS_INFO = {
    "nenhum":  {"nome": "Sem Rio",     "penalidade_ataque": 0.00},
    "pequeno": {"nome": "Rio Pequeno", "penalidade_ataque": -0.30},
    "grande":  {"nome": "Rio Grande",  "penalidade_ataque": -0.60},
}

# Textos para o site (o que não vem do jogo)
TEXTOS = {
    "infantaria": ("Infantaria", "Barata e resistente. É a principal fonte de organização da divisão."),
    "motorizada": ("Infantaria Motorizada", "Infantaria sobre caminhões: mesma organização (60), mais breakthrough (5.0) e hardness (10%), ideal para acompanhar blindados."),
    "alpinistas": ("Alpinistas", "Força especial com alta organização e bônus de ataque em colinas (+20%) e montanhas (+35%)."),
    "fuzileiros": ("Fuzileiros", "Força especial com alta organização e bônus de ataque em pântanos (+30%) e travessia de rios (+30%)."),
    "artilharia": ("Artilharia", "Muito dano contra infantaria e +10% contra fortes, mas não tem organização própria."),
    "antitanque": ("Antitanque", "Especializado em furar blindagem e +10% contra fortes. Pouca utilidade contra infantaria."),
    "tanque_leve": ("Tanque Leve", "Blindado ágil e mais barato para romper linhas, mas com pouca organização."),
    "tanque_medio": ("Tanque Médio", "O blindado mais versátil do jogo: alto ataque, ótimo breakthrough, boa blindagem e custo equilibrado."),
    "tanque_pesado": ("Tanque Pesado", "Blindagem altíssima, ótimo breakthrough e +10% contra fortes, mas caro e penalizado em terrenos difíceis."),
    "engenharia": ("Companhia de Engenharia", "Suporte (largura 0) que adiciona defesa, organização razoável e +10% de ataque contra fortes para a divisão."),
    "artilharia_suporte": ("Companhia de Artilharia", "Suporte (largura 0) barato que adiciona bom soft attack sem ocupar espaço na grade de combate."),
    "antiaerea_suporte": ("Companhia Antiaérea", "Suporte (largura 0) que oferece piercing (25) e reduz até 75% do impacto do CAS inimigo."),
    "antitanque_suporte": ("Companhia Antitanque", "Suporte (largura 0) com altíssimo piercing (51) e hard attack contra divisões blindadas."),
    "reconhecimento": ("Companhia de Reconhecimento", "Suporte (largura 0) barato com boa organização (20) e defesa adicional."),
}

NIVEIS_EQUIPAMENTO = {
    1: "Nível I (1936)",
    2: "Nível II (1939/40)",
    3: "Nível III (1942/43)",
}

STATS = ["largura", "soft_attack", "hard_attack", "defense", "breakthrough", "org", "armor", "piercing", "hardness", "air_attack", "custo_ic"]


def carregar_batalhoes_por_nivel():
    """Carrega os stats extraídos do jogo agrupados por nível de equipamento (1, 2 e 3)."""
    tabela = pd.read_csv(CAMINHO_STATUS)
    por_nivel = {}
    for nivel in NIVEIS_EQUIPAMENTO:
        sub = tabela[tabela["nivel"] == nivel].set_index("batalhao")
        batalhoes = {}
        for chave, (nome, descricao) in TEXTOS.items():
            linha = sub.loc[chave]
            batalhoes[chave] = {
                "nome": nome,
                "descricao": descricao,
                "tipo": str(linha["tipo"]),
                "nivel": nivel,
            }
            batalhoes[chave].update({stat: float(linha[stat]) for stat in STATS})
            batalhoes[chave]["ataque_terreno"] = {t: float(linha[f"ataque_{t}"]) for t in TERRENOS}
            batalhoes[chave]["ataque_forte"] = float(linha["ataque_forte"])
            batalhoes[chave]["ataque_rio"] = float(linha["ataque_rio"])
        por_nivel[nivel] = batalhoes
    return por_nivel


BATALHOES_POR_NIVEL = carregar_batalhoes_por_nivel()
BATALHOES = BATALHOES_POR_NIVEL[1]
BATALHOES_COMBATE = {k: v for k, v in BATALHOES.items() if v["tipo"] == "combate"}
COMPANHIAS_SUPORTE = {k: v for k, v in BATALHOES.items() if v["tipo"] == "suporte"}


def stats_divisao(composicao, nivel=1):
    """
    Calcula os stats de uma divisão a partir dos batalhões de combate e companhias de suporte.
    composicao: dicionário {tipo: quantidade}, ex.: {"infantaria": 7, "artilharia": 2, "engenharia": 1}
    nivel: nível tecnológico de equipamento (1 = 1936, 2 = 1939/40, 3 = 1942/43).

    Regras (simplificação fiel das regras do jogo):
      - ataques, defesa, breakthrough, air_attack e custo_ic: SOMA de todas as unidades
      - organização: MÉDIA de todas as unidades (combate + suporte)
      - hardness: MÉDIA apenas dos batalhões de combate (suporte não dilui hardness no HOI4)
      - blindagem e piercing: 40% do MAIOR valor + 60% da MÉDIA
    """
    if nivel not in BATALHOES_POR_NIVEL:
        raise ValueError(f"Nível de equipamento inválido: {nivel}. Use 1, 2 ou 3.")
    tabela = BATALHOES_POR_NIVEL[nivel]

    unidades = [(tabela[tipo], qtd) for tipo, qtd in composicao.items() if qtd > 0]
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


def terreno_efetivo(composicao, terreno, fort_level=0, rio="nenhum"):
    """
    Modificador efetivo de terreno, travessia de rio e ataque a fortes de uma divisão,
    seguindo as regras oficiais do Hearts of Iron IV (00_terrain.txt + 00_defines.lua):

      mod_terreno = max(0.10, 1.0 + penalidade_base_terreno + media(bonus_terreno_combate))
      mod_rio     = max(0.10, 1.0 + penalidade_rio + media(bonus_rio_combate))   [se rio != "nenhum"]

    Exemplos reais:
      - 100% Fuzileiros no Pântano (-40% base + 30% fuzileiros) = 0.90 (-10%)
      - 100% Fuzileiros em Rio Pequeno (-30% + 30%) = 1.00 (anula o rio!)
      - 100% Fuzileiros em Rio Grande (-60% + 30%) = 0.70 (-30%)
      - 100% Tanque Pesado em Rio Grande (-60% - 40%) = 0.10 (-90%)
    """
    if terreno not in TERRENOS_INFO:
        raise ValueError(f"Terreno inválido: '{terreno}'. Use um de {list(TERRENOS_INFO)}.")
    if rio not in RIOS_INFO:
        raise ValueError(f"Tipo de rio inválido: '{rio}'. Use um de {list(RIOS_INFO)}.")

    total_combate = 0
    soma_terreno = 0.0
    soma_forte = 0.0
    soma_rio = 0.0

    for tipo, qtd in composicao.items():
        if qtd <= 0:
            continue
        b = BATALHOES[tipo]
        if b["tipo"] != "combate":
            continue
        total_combate += qtd
        soma_terreno += qtd * b["ataque_terreno"][terreno]
        soma_forte += qtd * b["ataque_forte"]
        soma_rio += qtd * b["ataque_rio"]

    media_terreno = (soma_terreno / total_combate) if total_combate > 0 else 0.0
    penalidade_base = TERRENOS_INFO[terreno]["penalidade_ataque"]
    mod = max(0.10, 1.0 + penalidade_base + media_terreno)

    if rio != "nenhum":
        media_rio = (soma_rio / total_combate) if total_combate > 0 else 0.0
        penalidade_rio = RIOS_INFO[rio]["penalidade_ataque"]
        mod *= max(0.10, 1.0 + penalidade_rio + media_rio)

    if fort_level > 0:
        bonus_forte = (soma_forte / total_combate) if total_combate > 0 else 0.0
        if composicao.get("engenharia", 0) > 0:
            bonus_forte += BATALHOES["engenharia"]["ataque_forte"]
        mod *= 1.0 + bonus_forte

    return mod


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
