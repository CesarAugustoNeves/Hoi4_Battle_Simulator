import random
from pathlib import Path

import pandas as pd

from dataset.Combate import simular_batalha
from backend.batalhoes import (
    BATALHOES_COMBATE,
    COMPANHIAS_SUPORTE,
    TERRENOS,
    LARGURA_MAXIMA,
    MAX_BATALHOES,
    stats_divisao,
    terreno_efetivo,
)

# Semente fixa: rodar de novo gera exatamente o mesmo dataset
random.seed(42)

dados_batalhas = []
quantidade_batalhas = 25000


def sortear_divisao():
    """
    Sorteia uma divisão entre todas as que o site permite montar:
    pelo menos 1 batalhão de combate, no máximo 25 batalhões, largura até 40
    e de 0 a 5 companhias de suporte (no máximo 1 de cada).

    Combina três perfis para cobrir bem desde divisões básicas da IA (ex.: 6 Inf, 9 Inf)
    até divisões completas de infantaria/blindados e casos extremos:
      - 35% divisões leves/padrão de infantaria ou especialistas (largura 8–24, 0–2 suportes);
      - 45% divisões completas com base de infantaria, blindados ou mista (largura até 40);
      - 20% subconjunto aleatório livre de 1 a 4 tipos de combate.
    """
    tipos = list(BATALHOES_COMBATE)
    inf_base = ["infantaria", "motorizada", "alpinistas", "fuzileiros"]
    tanque_base = ["tanque_leve", "tanque_medio", "tanque_pesado"]
    suportes_disponiveis = list(COMPANHIAS_SUPORTE)

    r = random.random()
    if r < 0.35:
        # Divisão leve/padrão de infantaria ou forças especiais (ex.: 6 Inf, 9 Inf, 9/1, 7/2)
        base = [random.choice(inf_base)]
        if random.random() < 0.55:
            base.append(random.choice(["artilharia", "antitanque"]))
        largura_alvo = random.randint(8, 24)
        while True:
            divisao = {tipo: 0 for tipo in tipos}
            for tipo in base:
                w = int(BATALHOES_COMBATE[tipo]["largura"])
                maximo = max(1, min(MAX_BATALHOES, largura_alvo // w))
                divisao[tipo] = random.randint(1, maximo)
            total = sum(divisao.values())
            largura = sum(BATALHOES_COMBATE[tipo]["largura"] * qtd for tipo, qtd in divisao.items())
            if 0 < total <= MAX_BATALHOES and largura <= largura_alvo:
                break
        qtd_suportes = random.randint(0, 2)
    else:
        if r < 0.80:
            # Divisão completa com base de infantaria, blindados ou mista
            modo = random.choice(["inf", "inf", "tanque", "mista"])
            if modo == "inf":
                base = [random.choice(inf_base)]
            elif modo == "tanque":
                base = [random.choice(tanque_base)]
            else:
                base = [random.choice(inf_base), random.choice(tanque_base)]
            extras = [t for t in tipos if t not in base]
            qtd_extras = random.randint(0, min(2, len(extras)))
            tipos_ativos = base + random.sample(extras, qtd_extras)
        else:
            qtd_tipos = random.randint(1, min(4, len(tipos)))
            tipos_ativos = random.sample(tipos, qtd_tipos)

        while True:
            divisao = {tipo: 0 for tipo in tipos}
            for tipo in tipos_ativos:
                maximo = min(MAX_BATALHOES, LARGURA_MAXIMA // int(BATALHOES_COMBATE[tipo]["largura"]))
                divisao[tipo] = random.randint(1, maximo)
            total = sum(divisao.values())
            largura = sum(BATALHOES_COMBATE[tipo]["largura"] * qtd for tipo, qtd in divisao.items())
            if 0 < total <= MAX_BATALHOES and largura <= LARGURA_MAXIMA:
                break
        qtd_suportes = random.randint(0, len(suportes_disponiveis))

    for sup in random.sample(suportes_disponiveis, qtd_suportes):
        divisao[sup] = 1

    return divisao


print(f"Gerando {quantidade_batalhas} batalhas simuladas...")

for i in range(quantidade_batalhas):
    # Atributos da Divisão Atacante (calculados a partir dos batalhões e nível de equipamento 1, 2 ou 3)
    divisao_atacante = sortear_divisao()
    nivel_atk = random.choice([1, 2, 3])
    atk = stats_divisao(divisao_atacante, nivel=nivel_atk)
    atk_soft_attack = round(atk["soft_attack"], 2)
    atk_hard_attack = round(atk["hard_attack"], 2)
    atk_breakthrough = round(atk["breakthrough"], 2)
    atk_org = round(atk["org"], 2)
    atk_armor = round(atk["armor"], 2)
    atk_piercing = round(atk["piercing"], 2)
    atk_hardness = round(atk["hardness"], 2)
    atk_air_attack = round(atk["air_attack"], 2)
    atk_supply = round(random.uniform(0.3, 1.0), 2)
    atk_planning = round(random.uniform(0.0, 0.30), 2)  # Barra de planejamento (0% a +30%, PLANNING_MAX)

    # Atributos da Divisão Defensora (também com nível de equipamento 1, 2 ou 3)
    divisao_defensora = sortear_divisao()
    nivel_def = random.choice([1, 2, 3])
    dfs = stats_divisao(divisao_defensora, nivel=nivel_def)
    def_defense = round(dfs["defense"], 2)
    def_soft_attack = round(dfs["soft_attack"], 2)
    def_hard_attack = round(dfs["hard_attack"], 2)
    def_org = round(dfs["org"], 2)
    def_armor = round(dfs["armor"], 2)
    def_hardness = round(dfs["hardness"], 2)
    def_piercing = round(dfs["piercing"], 2)
    # Cobre desde divisões em movimento (0) e IA padrão sem engenharia (5) até fortificadas/Grand Battleplan (15-25)
    def_entrenchment = random.choice([0, 0, 2, 5, 5, 8, 10, 12, 15, 20, 25])
    def_supply = round(random.uniform(0.3, 1.0), 2)

    # Atributos do Campo de Batalha
    terreno = random.choice(list(TERRENOS))  # Todos os 8 terrenos oficiais do HOI4
    rio = random.choice(["nenhum", "nenhum", "nenhum", "nenhum", "pequeno", "grande"])  # Sem rio, Rio Pequeno (-30%) ou Rio Grande (-60%)
    fort_level = random.choice([0, 0, 0, 0, 0, 1, 2, 3, 5, 10])  # Metade linha aberta (0), metade fortes 1-10
    terrain_mod = round(terreno_efetivo(divisao_atacante, terreno, fort_level=fort_level, rio=rio), 3)
    air_superiority = random.choice([-1.0, -0.5, 0.0, 0.0, 0.5, 1.0])  # Ar Vermelho (-1) -> Disputado (0) -> Ar Verde (+1)
    cas_support = random.choice([0, 0, 1])  # 1 para suporte aéreo do atacante presente
    def_cas_support = random.choice([0, 0, 1])  # 1 para suporte aéreo do defensor presente

    #-------------------- Matemática do Combate -------------------------#

    resultado = simular_batalha(
        atk_soft_attack=atk_soft_attack, atk_hard_attack=atk_hard_attack,
        atk_breakthrough=atk_breakthrough, atk_org=atk_org, atk_armor=atk_armor,
        atk_hardness=atk_hardness, atk_supply=atk_supply,
        def_defense=def_defense, def_soft_attack=def_soft_attack, def_hard_attack=def_hard_attack,
        def_org=def_org, def_piercing=def_piercing, def_entrenchment=def_entrenchment, def_supply=def_supply,
        terrain_mod=terrain_mod, fort_level=fort_level, cas_support=cas_support,
        def_cas_support=def_cas_support, atk_air_attack=atk_air_attack, atk_planning=atk_planning,
        atk_piercing=atk_piercing, def_armor=def_armor, def_hardness=def_hardness,
        air_superiority=air_superiority,
    )

    # 1 se Atacante venceu, 0 se Defensor venceu
    victory = resultado["victory"]

    dados_batalhas.append({
        'atk_soft_attack': atk_soft_attack,
        'atk_hard_attack': atk_hard_attack,
        'atk_breakthrough': atk_breakthrough,
        'atk_org': atk_org,
        'atk_armor': atk_armor,
        'atk_piercing': atk_piercing,
        'atk_hardness': atk_hardness,
        'atk_air_attack': atk_air_attack,
        'atk_supply': atk_supply,
        'atk_planning': atk_planning,
        'def_defense': def_defense,
        'def_soft_attack': def_soft_attack,
        'def_hard_attack': def_hard_attack,
        'def_org': def_org,
        'def_armor': def_armor,
        'def_hardness': def_hardness,
        'def_piercing': def_piercing,
        'def_entrenchment': def_entrenchment,
        'def_supply': def_supply,
        'terrain_mod': terrain_mod,
        'fort_level': fort_level,
        'air_superiority': air_superiority,
        'cas_support': cas_support,
        'def_cas_support': def_cas_support,
        'victory': victory
    })

df_batalhas = pd.DataFrame(dados_batalhas)
caminho_saida = Path(__file__).resolve().parent / 'dataset_treinamento_ia.csv'
df_batalhas.to_csv(caminho_saida, index=False)

print(f"✅ Dataset '{caminho_saida.name}' gerado com sucesso em dataset/!")
print(f"   Vitórias do atacante: {df_batalhas['victory'].mean():.1%}")
