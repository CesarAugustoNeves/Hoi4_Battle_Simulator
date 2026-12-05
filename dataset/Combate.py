FATOR_CALIBRACAO_DEFESA = 0.3
DANO_MAXIMO_POR_TURNO = 60

# Constantes extraídas de common/defines/00_defines.lua do HOI4:
AIR_SUPPORT_BASE = 0.25                        # Bônus base de CAS no combate terrestre (+25%)
ENEMY_AIR_SUPERIORITY_IMPACT = 0.35            # Impacto máximo do domínio aéreo/CAS inimigo na resistência (-35%)
ANTI_AIR_MAX_REDUCTION = 0.75                  # Redução máxima do impacto aéreo inimigo com Antiaérea (-75%)
PLANNING_MAX = 0.30                            # Bônus base máximo da barra de planejamento (+30%)


def simular_batalha(
    atk_soft_attack, atk_hard_attack, atk_breakthrough, atk_org, atk_armor, atk_hardness, atk_supply,
    def_defense, def_soft_attack, def_hard_attack, def_org, def_piercing, def_entrenchment, def_supply,
    terrain_mod, fort_level, cas_support,
    def_cas_support=0, atk_air_attack=0.0, atk_planning=0.0,
    atk_piercing=0.0, def_armor=0.0, def_hardness=0.2,
):
    # Redução do impacto do CAS inimigo via Antiaérea (até 75%, conforme 00_defines.lua)
    reducao_aa = min(ANTI_AIR_MAX_REDUCTION, atk_air_attack * 0.05) if atk_air_attack > 0 else 0.0

    # Bônus da barra de planejamento do atacante (0% a +30% base; aplica em ataque e breakthrough no HOI4)
    bonificacao_planejamento = 1.0 + max(0.0, min(PLANNING_MAX, atk_planning))

    # Poder ofensivo de cada lado usando a regra real de hardness do HOI4:
    # ataque contra alvo = soft_attack * (1 - hardness_alvo) + hard_attack * hardness_alvo
    penalidade_fortes = max(0.1, 1.0 - (fort_level * 0.15))
    bonificacao_cas_atk = (1.0 + AIR_SUPPORT_BASE) if cas_support == 1 else 1.0
    bonificacao_cas_def = (1.0 + AIR_SUPPORT_BASE * (1.0 - reducao_aa)) if def_cas_support == 1 else 1.0

    atk_base = (atk_soft_attack * (1.0 - def_hardness)) + (atk_hard_attack * def_hardness)
    def_base = (def_soft_attack * (1.0 - atk_hardness)) + (def_hard_attack * atk_hardness)

    atk_efetivo = atk_base * terrain_mod * penalidade_fortes * atk_supply * bonificacao_cas_atk * bonificacao_planejamento
    def_efetivo = def_base * def_supply * bonificacao_cas_def

    # Poder de resistência de cada lado (terreno, planejamento e CAS inimigo afetam o breakthrough do atacante)
    penalidade_ar_atk = (1.0 - ENEMY_AIR_SUPERIORITY_IMPACT * (1.0 - reducao_aa)) if def_cas_support == 1 else 1.0
    def_resistencia = def_defense * (1 + (def_entrenchment * 0.02)) * FATOR_CALIBRACAO_DEFESA
    atk_resistencia = atk_breakthrough * (1 + (atk_hardness * 0.3)) * terrain_mod * penalidade_ar_atk * bonificacao_planejamento

    # Blindagem bidirecional (Armor vs Piercing nos dois lados):
    # - Atacante blindado não perfurado causa +50% de dano
    # - Defensor blindado não perfurado recebe -50% de dano (torna Antitanque indispensável contra tanques!)
    multiplicador_dano_tanque = 1.5 if (atk_armor > def_piercing and atk_hardness > 0.3) else 1.0
    penalidade_blindagem_defensor = 0.5 if (def_armor > atk_piercing and def_hardness > 0.3) else 1.0

    # Dano por turno
    dano_no_defensor = (
        (atk_efetivo / max(0.1, atk_efetivo + def_resistencia))
        * DANO_MAXIMO_POR_TURNO
        * multiplicador_dano_tanque
        * penalidade_blindagem_defensor
    )
    dano_no_atacante = (def_efetivo / max(0.1, def_efetivo + atk_resistencia)) * DANO_MAXIMO_POR_TURNO

    turnos_defensor = def_org / max(0.1, dano_no_defensor)
    turnos_atacante = atk_org / max(0.1, dano_no_atacante)

    victory = 1 if turnos_defensor < turnos_atacante else 0

    return {
        "atk_efetivo": atk_efetivo,
        "def_efetivo": def_efetivo,
        "atk_resistencia": atk_resistencia,
        "def_resistencia": def_resistencia,
        "multiplicador_dano_tanque": multiplicador_dano_tanque,
        "penalidade_blindagem_defensor": penalidade_blindagem_defensor,
        "dano_no_defensor": dano_no_defensor,
        "dano_no_atacante": dano_no_atacante,
        "turnos_defensor": turnos_defensor,
        "turnos_atacante": turnos_atacante,
        "victory": victory,
    }