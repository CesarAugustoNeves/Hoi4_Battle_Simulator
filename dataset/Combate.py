# Constantes oficiais extraídas de common/defines/00_defines.lua do HOI4:
BASE_CHANCE_TO_AVOID_HIT = 0.90                # 90% de esquiva enquanto há Defesa/Breakthrough (10% de acerto)
CHANCE_TO_AVOID_HIT_AT_NO_DEF = 0.60           # 60% de esquiva para ataques excedentes (40% de acerto — 4x mais dano)
CHANCE_ACERTO_DEFENDIDO = 1.0 - BASE_CHANCE_TO_AVOID_HIT          # 0.10
CHANCE_ACERTO_EXCEDENTE = 1.0 - CHANCE_TO_AVOID_HIT_AT_NO_DEF     # 0.40
DIG_IN_FACTOR = 0.02                           # +2% de ataque e defesa por ponto de entrincheiramento
AIR_SUPPORT_BASE = 0.25                        # Bônus base de CAS no combate terrestre (+25%)
ENEMY_AIR_SUPERIORITY_IMPACT = 0.35            # Impacto máximo do domínio aéreo/CAS inimigo na resistência (-35%)
ANTI_AIR_MAX_REDUCTION = 0.75                  # Redução máxima do impacto aéreo inimigo com Antiaérea (-75%)
PLANNING_MAX = 0.30                            # Bônus base máximo da barra de planejamento (+30%)


def _calcular_acertos_hoi4(ataque_efetivo, defesa_ou_breakthrough):
    """
    Fórmula oficial de acertos do Hearts of Iron IV (00_defines.lua):
      - Cada ponto de ataque bloqueado por Defesa/Breakthrough tem 10% de chance de acerto;
      - Cada ponto de ataque excedente (sem defesa restante) tem 40% de chance de acerto (4x mais dano).
    """
    bloqueado = min(ataque_efetivo, defesa_ou_breakthrough)
    excedente = max(0.0, ataque_efetivo - defesa_ou_breakthrough)
    return (bloqueado * CHANCE_ACERTO_DEFENDIDO) + (excedente * CHANCE_ACERTO_EXCEDENTE)


def simular_batalha(
    atk_soft_attack, atk_hard_attack, atk_breakthrough, atk_org, atk_armor, atk_hardness, atk_supply,
    def_defense, def_soft_attack, def_hard_attack, def_org, def_piercing, def_entrenchment, def_supply,
    terrain_mod, fort_level, cas_support,
    def_cas_support=0, atk_air_attack=0.0, atk_planning=0.0,
    atk_piercing=0.0, def_armor=0.0, def_hardness=0.2,
):
    # Redução do impacto do CAS inimigo via Antiaérea (até 75%, conforme 00_defines.lua)
    reducao_aa = min(ANTI_AIR_MAX_REDUCTION, atk_air_attack * 0.05) if atk_air_attack > 0 else 0.0

    # Bônus de planejamento do atacante (0% a +30%) e entrincheiramento do defensor (+2%/ponto em ataque e defesa)
    bonificacao_planejamento = 1.0 + max(0.0, min(PLANNING_MAX, atk_planning))
    bonificacao_entrincheiramento = 1.0 + (max(0.0, def_entrenchment) * DIG_IN_FACTOR)

    # Poder ofensivo de cada lado usando a regra real de hardness do HOI4:
    # ataque contra alvo = soft_attack * (1 - hardness_alvo) + hard_attack * hardness_alvo
    penalidade_fortes = max(0.1, 1.0 - (fort_level * 0.15))
    bonificacao_cas_atk = (1.0 + AIR_SUPPORT_BASE) if cas_support == 1 else 1.0
    bonificacao_cas_def = (1.0 + AIR_SUPPORT_BASE * (1.0 - reducao_aa)) if def_cas_support == 1 else 1.0

    atk_base = (atk_soft_attack * (1.0 - def_hardness)) + (atk_hard_attack * def_hardness)
    def_base = (def_soft_attack * (1.0 - atk_hardness)) + (def_hard_attack * atk_hardness)

    atk_efetivo = atk_base * terrain_mod * penalidade_fortes * atk_supply * bonificacao_cas_atk * bonificacao_planejamento
    def_efetivo = def_base * def_supply * bonificacao_entrincheiramento * bonificacao_cas_def

    # Defesa do defensor e Breakthrough do atacante com modificadores oficiais
    penalidade_ar_atk = (1.0 - ENEMY_AIR_SUPERIORITY_IMPACT * (1.0 - reducao_aa)) if def_cas_support == 1 else 1.0
    def_resistencia = def_defense * bonificacao_entrincheiramento * def_supply
    atk_resistencia = atk_breakthrough * terrain_mod * atk_supply * penalidade_ar_atk * bonificacao_planejamento

    # Blindagem bidirecional (Armor vs Piercing nos dois lados):
    # Divisão blindada não perfurada causa +50% de dano de organização e recebe -50% de dano
    atk_blindado_nao_perfurado = atk_armor > def_piercing and atk_hardness > 0.3
    def_blindado_nao_perfurado = def_armor > atk_piercing and def_hardness > 0.3

    multiplicador_dano_tanque = 1.5 if atk_blindado_nao_perfurado else 1.0
    penalidade_blindagem_atacante = 0.5 if atk_blindado_nao_perfurado else 1.0
    penalidade_blindagem_defensor = 0.5 if def_blindado_nao_perfurado else 1.0
    multiplicador_dano_defensor = 1.5 if def_blindado_nao_perfurado else 1.0

    # Acertos esperados por turno usando a fórmula oficial do HOI4 (10% bloqueado / 40% excedente)
    acertos_no_defensor = _calcular_acertos_hoi4(atk_efetivo, def_resistencia)
    acertos_no_atacante = _calcular_acertos_hoi4(def_efetivo, atk_resistencia)

    dano_no_defensor = acertos_no_defensor * multiplicador_dano_tanque * penalidade_blindagem_defensor
    dano_no_atacante = acertos_no_atacante * multiplicador_dano_defensor * penalidade_blindagem_atacante

    turnos_defensor = def_org / max(0.01, dano_no_defensor)
    turnos_atacante = atk_org / max(0.01, dano_no_atacante)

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