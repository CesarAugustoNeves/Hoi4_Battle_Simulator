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

# Unidades usadas no projeto, com o equipamento do início do jogo (1936)
BATALHOES = {
    # Regimentos de combate (vão na grade 5x5)
    "infantaria": {"tipo": "combate", "arquivo": "infantry.txt", "sub_unit": "infantry", "equipamento": "infantry_equipment_1"},
    "motorizada": {"tipo": "combate", "arquivo": "infantry.txt", "sub_unit": "motorized", "equipamento": "infantry_equipment_1", "equipamento_extra": "motorized_equipment_1"},
    "alpinistas": {"tipo": "combate", "arquivo": "infantry.txt", "sub_unit": "mountaineers", "equipamento": "infantry_equipment_1"},
    "fuzileiros": {"tipo": "combate", "arquivo": "infantry.txt", "sub_unit": "marine", "equipamento": "infantry_equipment_1"},
    "artilharia": {"tipo": "combate", "arquivo": "artillery_brigade.txt", "sub_unit": "artillery_brigade", "equipamento": "artillery_equipment_1"},
    "antitanque": {"tipo": "combate", "arquivo": "anti_tank_brigade.txt", "sub_unit": "anti_tank_brigade", "equipamento": "anti_tank_equipment_1"},
    # Tanques não têm equipamento pronto: cada país monta o seu no designer.
    # Usamos os chassis iniciais (1934/1936/1938) com módulos padrão do jogo.
    "tanque_leve": {
        "tipo": "combate",
        "arquivo": "light_armor.txt", "sub_unit": "light_armor", "equipamento": "light_tank_chassis_1",
        "modulos": ["tank_light_one_man_tank_turret", "tank_bogie_suspension", "tank_riveted_armor",
                    "tank_gasoline_engine", "tank_heavy_machine_gun"],
    },
    "tanque_medio": {
        "tipo": "combate",
        "arquivo": "medium_armor.txt", "sub_unit": "medium_armor", "equipamento": "medium_tank_chassis_1",
        "modulos": ["tank_medium_two_man_tank_turret", "tank_bogie_suspension", "tank_riveted_armor",
                    "tank_gasoline_engine", "tank_medium_cannon"],
    },
    "tanque_pesado": {
        "tipo": "combate",
        "arquivo": "heavy_armor.txt", "sub_unit": "heavy_armor", "equipamento": "heavy_tank_chassis_1",
        "modulos": ["tank_heavy_two_man_tank_turret", "tank_bogie_suspension", "tank_riveted_armor",
                    "tank_gasoline_engine", "tank_small_cannon"],
    },
    # Companhias de suporte (vão na coluna de 5 slots, largura = 0, máx. 1 de cada)
    "engenharia": {"tipo": "suporte", "arquivo": "engineer.txt", "sub_unit": "engineer", "equipamento": "infantry_equipment_1"},
    "artilharia_suporte": {"tipo": "suporte", "arquivo": "artillery.txt", "sub_unit": "artillery", "equipamento": "artillery_equipment_1"},
    "antiaerea_suporte": {"tipo": "suporte", "arquivo": "anti-air.txt", "sub_unit": "anti_air", "equipamento": "anti_air_equipment_1"},
    "antitanque_suporte": {"tipo": "suporte", "arquivo": "anti_tank.txt", "sub_unit": "anti_tank", "equipamento": "anti_tank_equipment_1"},
    "reconhecimento": {"tipo": "suporte", "arquivo": "recon.txt", "sub_unit": "recon", "equipamento": "infantry_equipment_1"},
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
    for nome_projeto, info in BATALHOES.items():
        sub_unit = para_dict(ler_arquivo(os.path.join(pasta_unidades, info["arquivo"])))["sub_units"][info["sub_unit"]]

        stats = stats_do_equipamento(info["equipamento"], equipamentos)
        if "equipamento_extra" in info:
            extra_stats = stats_do_equipamento(info["equipamento_extra"], equipamentos)
            for chave in STATS:
                if chave != "build_cost_ic":
                    stats[chave] += extra_stats[chave]
        if "modulos" in info:
            stats = aplicar_modulos(stats, info["modulos"], modulos)

        # Modificadores do próprio batalhão (ex.: tanque leve tem breakthrough = 0.15, ou seja, +15%)
        for chave in STATS:
            if chave != "build_cost_ic" and isinstance(sub_unit.get(chave), (int, float)):
                stats[chave] *= 1 + sub_unit[chave]

        # Custo industrial (IC) total de uma unidade = soma de (qtd * custo unitário) de cada equipamento em need
        arquetipo_principal = equipamentos[info["equipamento"]].get("archetype", info["equipamento"])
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
            "tipo": info["tipo"],
            "sub_unit_jogo": info["sub_unit"],
            "equipamento_jogo": info["equipamento"],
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
