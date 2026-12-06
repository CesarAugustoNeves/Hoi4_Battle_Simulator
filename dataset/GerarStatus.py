"""
Extrai dos arquivos do Hearts of Iron IV os stats dos batalhões usados no projeto
e salva em status_base_hoi4.csv.

Como o jogo define um batalhão:
  - O BATALHÃO (common/units/*.txt, bloco "sub_units") define largura, organização,
    modificadores próprios (ex.: tanque leve +15% de breakthrough) e penalidades de terreno.
  - O EQUIPAMENTO (common/units/equipment/*.txt) define ataque, defesa, blindagem etc.
    Cada versão do equipamento herda os valores da versão anterior e muda alguns.
  - O TANQUE é montado no "designer": chassi + módulos (torre, arma, motor...).
    Os módulos somam valores (add_stats) e multiplicam valores (multiply_stats).

Uso (na raiz do projeto):
    python dataset/GerarStatus.py
    python dataset/GerarStatus.py "D:\\outro\\caminho\\Hearts of Iron IV\\common\\units"
"""

import os
import re
import sys

import pandas as pd

pasta_unidades = r"C:\Program Files (x86)\Steam\steamapps\common\Hearts of Iron IV\common\units"
if len(sys.argv) > 1:
    pasta_unidades = sys.argv[1]

pasta_equipamentos = os.path.join(pasta_unidades, "equipment")
pasta_modulos = os.path.join(pasta_equipamentos, "modules")

# Unidades usadas no projeto, com equipamentos dos 3 níveis oficiais (1936, 1939/40 e 1942/43)
NIVEIS = (1, 2, 3)

BATALHOES = {
    # Regimentos de combate (vão na grade 5x5)
    "infantaria": {
        "tipo": "combate", "arquivo": "infantry.txt", "sub_unit": "infantry",
        "equipamentos": {1: "infantry_equipment_1", 2: "infantry_equipment_2", 3: "infantry_equipment_3"},
    },
    "motorizada": {
        "tipo": "combate", "arquivo": "infantry.txt", "sub_unit": "motorized",
        "equipamentos": {1: "infantry_equipment_1", 2: "infantry_equipment_2", 3: "infantry_equipment_3"},
        "equipamento_extra": "motorized_equipment_1",
    },
    "alpinistas": {
        "tipo": "combate", "arquivo": "infantry.txt", "sub_unit": "mountaineers",
        "equipamentos": {1: "infantry_equipment_1", 2: "infantry_equipment_2", 3: "infantry_equipment_3"},
    },
    "fuzileiros": {
        "tipo": "combate", "arquivo": "infantry.txt", "sub_unit": "marine",
        "equipamentos": {1: "infantry_equipment_1", 2: "infantry_equipment_2", 3: "infantry_equipment_3"},
    },
    "artilharia": {
        "tipo": "combate", "arquivo": "artillery_brigade.txt", "sub_unit": "artillery_brigade",
        "equipamentos": {1: "artillery_equipment_1", 2: "artillery_equipment_2", 3: "artillery_equipment_3"},
    },
    "antitanque": {
        "tipo": "combate", "arquivo": "anti_tank_brigade.txt", "sub_unit": "anti_tank_brigade",
        "equipamentos": {1: "anti_tank_equipment_1", 2: "anti_tank_equipment_2", 3: "anti_tank_equipment_3"},
    },
    # Tanques: chassi + módulos correspondentes a cada era (I: 1936, II: 1939/40, III: 1942/43)
    "tanque_leve": {
        "tipo": "combate", "arquivo": "light_armor.txt", "sub_unit": "light_armor",
        "equipamentos": {1: "light_tank_chassis_1", 2: "light_tank_chassis_2", 3: "light_tank_chassis_3"},
        "modulos_por_nivel": {
            1: ["tank_light_one_man_tank_turret", "tank_bogie_suspension", "tank_riveted_armor", "tank_gasoline_engine", "tank_heavy_machine_gun"],
            2: ["tank_light_two_man_tank_turret", "tank_bogie_suspension", "tank_riveted_armor", "tank_gasoline_engine", "tank_small_cannon"],
            3: ["tank_light_two_man_tank_turret", "tank_bogie_suspension", "tank_welded_armor", "tank_gasoline_engine", "tank_small_cannon_2"],
        },
    },
    "tanque_medio": {
        "tipo": "combate", "arquivo": "medium_armor.txt", "sub_unit": "medium_armor",
        "equipamentos": {1: "medium_tank_chassis_1", 2: "medium_tank_chassis_2", 3: "medium_tank_chassis_3"},
        "modulos_por_nivel": {
            1: ["tank_medium_two_man_tank_turret", "tank_bogie_suspension", "tank_riveted_armor", "tank_gasoline_engine", "tank_medium_cannon"],
            2: ["tank_medium_three_man_tank_turret", "tank_bogie_suspension", "tank_welded_armor", "tank_gasoline_engine", "tank_medium_cannon"],
            3: ["tank_medium_three_man_tank_turret", "tank_bogie_suspension", "tank_welded_armor", "tank_gasoline_engine", "tank_medium_cannon_2"],
        },
    },
    "tanque_pesado": {
        "tipo": "combate", "arquivo": "heavy_armor.txt", "sub_unit": "heavy_armor",
        "equipamentos": {1: "heavy_tank_chassis_1", 2: "heavy_tank_chassis_2", 3: "heavy_tank_chassis_3"},
        "modulos_por_nivel": {
            1: ["tank_heavy_two_man_tank_turret", "tank_bogie_suspension", "tank_riveted_armor", "tank_gasoline_engine", "tank_small_cannon"],
            2: ["tank_heavy_three_man_tank_turret", "tank_bogie_suspension", "tank_welded_armor", "tank_gasoline_engine", "tank_heavy_cannon"],
            3: ["tank_heavy_three_man_tank_turret", "tank_bogie_suspension", "tank_welded_armor", "tank_gasoline_engine", "tank_heavy_cannon_2"],
        },
    },
    # Companhias de suporte (largura = 0, máx. 1 de cada)
    "engenharia": {
        "tipo": "suporte", "arquivo": "engineer.txt", "sub_unit": "engineer",
        "equipamentos": {1: "infantry_equipment_1", 2: "infantry_equipment_2", 3: "infantry_equipment_3"},
    },
    "artilharia_suporte": {
        "tipo": "suporte", "arquivo": "artillery.txt", "sub_unit": "artillery",
        "equipamentos": {1: "artillery_equipment_1", 2: "artillery_equipment_2", 3: "artillery_equipment_3"},
    },
    "antiaerea_suporte": {
        "tipo": "suporte", "arquivo": "anti-air.txt", "sub_unit": "anti_air",
        "equipamentos": {1: "anti_air_equipment_1", 2: "anti_air_equipment_2", 3: "anti_air_equipment_3"},
    },
    "antitanque_suporte": {
        "tipo": "suporte", "arquivo": "anti_tank.txt", "sub_unit": "anti_tank",
        "equipamentos": {1: "anti_tank_equipment_1", 2: "anti_tank_equipment_2", 3: "anti_tank_equipment_3"},
    },
    "reconhecimento": {
        "tipo": "suporte", "arquivo": "recon.txt", "sub_unit": "recon",
        "equipamentos": {1: "infantry_equipment_1", 2: "infantry_equipment_2", 3: "infantry_equipment_3"},
    },
}

# Stats de equipamento que o projeto usa (nome no jogo -> nome no projeto)
STATS = {
    "soft_attack": "soft_attack",
    "hard_attack": "hard_attack",
    "defense": "defense",
    "breakthrough": "breakthrough",
    "armor_value": "armor",
    "ap_attack": "piercing",
    "hardness": "hardness",
    "air_attack": "air_attack",
    "build_cost_ic": "custo_ic",
}

# Todos os 8 terrenos terrestres oficiais do HOI4 (common/terrain/00_terrain.txt -> nome no projeto)
TERRENOS = {
    "plains": "planicie",
    "desert": "deserto",
    "forest": "floresta",
    "hills": "colina",
    "urban": "urbano",
    "jungle": "selva",
    "marsh": "pantano",
    "mountain": "montanha",
}


# ---------------------------------------------------------------------------
# Leitor do formato de script da Paradox:  chave = valor   ou   chave = { ... }
# ---------------------------------------------------------------------------
TOKEN = re.compile(r'"[^"]*"|[{}]|[<>]=?|=|[^\s{}=<>"]+')


def ler_arquivo(caminho):
    """Lê um arquivo do jogo e devolve uma lista de pares (chave, valor)."""
    with open(caminho, "r", encoding="utf-8-sig", errors="ignore") as arquivo:
        texto = re.sub(r"#[^\n]*", "", arquivo.read())   # remove comentários
    tokens = TOKEN.findall(texto)
    itens, _ = _ler_bloco(tokens, 0)
    return itens


def _ler_bloco(tokens, i):
    itens = []
    while i < len(tokens):
        token = tokens[i]
        if token == "}":
            return itens, i + 1
        if i + 1 < len(tokens) and tokens[i + 1] in ("=", "<", ">", "<=", ">="):
            chave, i = token.strip('"'), i + 2
            if tokens[i] == "{":
                valor, i = _ler_bloco(tokens, i + 1)
            else:
                valor, i = _converter(tokens[i]), i + 1
            itens.append((chave, valor))
        elif token == "{":
            valor, i = _ler_bloco(tokens, i + 1)
            itens.append((None, valor))
        else:
            itens.append((None, _converter(token)))
            i += 1
    return itens, i


def _converter(token):
    token = token.strip('"')
    try:
        return float(token) if "." in token else int(token)
    except ValueError:
        return token


def para_dict(itens):
    """Converte a lista de pares em dicionário (blocos internos também viram dicionário)."""
    resultado = {}
    for chave, valor in itens:
        if chave is not None:
            resultado[chave] = para_dict(valor) if isinstance(valor, list) else valor
    return resultado


def ler_blocos(pasta, nome_bloco):
    """Junta todos os blocos 'nome_bloco' de todos os .txt de uma pasta (ex.: todos os 'equipments')."""
    encontrados = {}
    for nome_arquivo in os.listdir(pasta):
        if nome_arquivo.endswith(".txt"):
            for chave, valor in ler_arquivo(os.path.join(pasta, nome_arquivo)):
                if chave == nome_bloco and isinstance(valor, list):
                    for nome, corpo in valor:
                        if nome is not None and isinstance(corpo, list):
                            encontrados[nome] = para_dict(corpo)
    return encontrados


# ---------------------------------------------------------------------------
# Cálculo dos stats
# ---------------------------------------------------------------------------
def stats_do_equipamento(nome, equipamentos):
    """
    Resolve a herança: começa pelos valores do arquétipo (ex.: infantry_equipment)
    e aplica, em ordem, as mudanças de cada versão até a versão pedida.
    """
    cadeia = []
    atual = nome
    while atual:
        cadeia.append(equipamentos[atual])
        atual = equipamentos[atual].get("parent")
    arquetipo = equipamentos[cadeia[0]["archetype"]] if "archetype" in cadeia[0] else {}

    stats = {chave: float(arquetipo.get(chave, 0)) for chave in STATS}
    for versao in reversed(cadeia):              # da versão mais antiga para a pedida
        for chave in STATS:
            if chave in versao:
                stats[chave] = float(versao[chave])
    return stats


def aplicar_modulos(stats, nomes_modulos, modulos):
    """Soma os add_stats de todos os módulos e depois aplica os multiply_stats."""
    multiplicadores = {chave: 0.0 for chave in STATS}
    for nome in nomes_modulos:
        modulo = modulos[nome]
        for chave, valor in modulo.get("add_stats", {}).items():
            if chave in stats:
                stats[chave] += valor
        for chave, valor in modulo.get("multiply_stats", {}).items():
            if chave in multiplicadores:
                multiplicadores[chave] += valor
    for chave in stats:
        stats[chave] *= 1 + multiplicadores[chave]
    return stats


def gerar_tabela():
    equipamentos = ler_blocos(pasta_equipamentos, "equipments")
    modulos = ler_blocos(pasta_modulos, "equipment_modules")

    linhas = []
    for nivel in NIVEIS:
        for nome_projeto, info in BATALHOES.items():
            sub_unit = para_dict(ler_arquivo(os.path.join(pasta_unidades, info["arquivo"])))["sub_units"][info["sub_unit"]]
            nome_eq = info["equipamentos"][nivel]

            stats = stats_do_equipamento(nome_eq, equipamentos)
            if "equipamento_extra" in info:
                extra_stats = stats_do_equipamento(info["equipamento_extra"], equipamentos)
                for chave in STATS:
                    if chave != "build_cost_ic":
                        stats[chave] += extra_stats[chave]
            if "modulos_por_nivel" in info:
                stats = aplicar_modulos(stats, info["modulos_por_nivel"][nivel], modulos)

            # Modificadores do próprio batalhão (ex.: tanque leve tem breakthrough = 0.15, ou seja, +15%)
            for chave in STATS:
                if chave != "build_cost_ic" and isinstance(sub_unit.get(chave), (int, float)):
                    stats[chave] *= 1 + sub_unit[chave]

            # Custo industrial (IC) total de uma unidade = soma de (qtd * custo unitário) de cada equipamento em need
            arquetipo_principal = equipamentos[nome_eq].get("archetype", nome_eq)
            custo_total = 0.0
            for eq_arq, qtd in sub_unit.get("need", {}).items():
                if not isinstance(qtd, (int, float)):
                    continue
                if eq_arq == arquetipo_principal:
                    custo_total += qtd * stats["build_cost_ic"]
                elif eq_arq in equipamentos:
                    custo_total += qtd * stats_do_equipamento(eq_arq, equipamentos)["build_cost_ic"]
            stats["build_cost_ic"] = custo_total

            linha = {
                "batalhao": nome_projeto,
                "nivel": nivel,
                "tipo": info["tipo"],
                "sub_unit_jogo": info["sub_unit"],
                "equipamento_jogo": nome_eq,
                "largura": sub_unit["combat_width"],
                "org": sub_unit["max_organisation"],   # o jogo escreve "organisation", com S
            }
            linha.update({STATS[chave]: round(valor, 2) for chave, valor in stats.items()})

            # Penalidade/bônus de ATAQUE por terreno, contra fortes e travessia de rio
            for terreno_jogo, terreno_projeto in TERRENOS.items():
                linha[f"ataque_{terreno_projeto}"] = sub_unit.get(terreno_jogo, {}).get("attack", 0)
            linha["ataque_forte"] = sub_unit.get("fort", {}).get("attack", 0)
            linha["ataque_rio"] = sub_unit.get("river", {}).get("attack", 0)

            linhas.append(linha)
    return pd.DataFrame(linhas)


if __name__ == "__main__":
    df = gerar_tabela()
    caminho_saida = os.path.join(os.path.dirname(os.path.abspath(__file__)), "status_base_hoi4.csv")
    df.to_csv(caminho_saida, index=False)

    print("✅ CSV 'status_base_hoi4.csv' gerado com sucesso!\n")
    pd.set_option("display.width", 200)
    print(df.drop(columns=["sub_unit_jogo", "equipamento_jogo"]).to_string(index=False))
