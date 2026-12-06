"""
Otimizador e Simulador de divisões do Otimizador de Divisões — HOI4.

Usa o modelo XGBoost treinado (backend/prever.py) e os stats reais extraídos do jogo
(backend/batalhoes.py) para:
  1. otimizar_divisao(): buscar a melhor composição de batalhões de combate e
     companhias de suporte para um cenário (respeitando doutrina, terreno, rio,
     fortes, múltiplas direções, planejamento, suprimento, CAS e orçamento de IC);
  2. simular_divisao(): avaliar uma divisão montada manualmente pelo usuário (modo 1x1).
"""

from itertools import product

from backend.batalhoes import (
    BATALHOES,
    BATALHOES_COMBATE,
    COMPANHIAS_SUPORTE,
    LARGURA_MAXIMA,
    MAX_BATALHOES,
    MAX_FORTE_AVANCADO,
    MAX_SUPORTE,
    NIVEIS_EQUIPAMENTO,
    RIOS_INFO,
    TERRENOS,
    TERRENOS_INFO,
    stats_divisao,
    terreno_efetivo,
)
from backend.prever import prever_lote


# Perfis padrão de divisões defensoras contra as quais otimizamos/simulamos o ataque.
INIMIGOS_PADRAO = {
    "infantaria_basica_ia": {
        "nome": "Infantaria Básica / IA (6 Inf)",
        "descricao": "Divisão leve comum da IA do jogo (6 Infantaria, sem suportes), entrincheiramento baixo (5).",
        "composicao": {"infantaria": 6},
        "entrenchment": 5,
        "supply": 1.0,
    },
    "infantaria_padrao_1936": {
        "nome": "Infantaria Padrão 1936 (9 Inf + Recon)",
        "descricao": "Template histórico típico da IA em 1936–39 (ex.: Polônia — 9 Infantaria + Reconhecimento, sem Engenharia).",
        "composicao": {"infantaria": 9, "reconhecimento": 1},
        "entrenchment": 5,
        "supply": 1.0,
    },
    "infantaria_entrincheirada": {
        "nome": "Infantaria Entrincheirada (9 Inf + Eng)",
        "descricao": "Linha defensiva clássica (9 Infantaria + Engenharia), alta defesa e organização, baixo piercing.",
        "composicao": {"infantaria": 9, "engenharia": 1},
        "entrenchment": 15,
        "supply": 1.0,
    },
    "infantaria_artilharia": {
        "nome": "Infantaria + Artilharia (7/2)",
        "descricao": "Template balanceado (7 Infantaria, 2 Artilharia + Suportes) com alto poder de fogo contra infantaria.",
        "composicao": {"infantaria": 7, "artilharia": 2, "engenharia": 1, "artilharia_suporte": 1},
        "entrenchment": 12,
        "supply": 1.0,
    },
    "defesa_antitanque": {
        "nome": "Defesa Antitanque",
        "descricao": "Infantaria reforçada com Antitanque e Antiaérea, preparada para perfurar blindados.",
        "composicao": {"infantaria": 8, "artilharia": 1, "antitanque": 2, "engenharia": 1, "antiaerea_suporte": 1},
        "entrenchment": 15,
        "supply": 1.0,
    },
    "blindada": {
        "nome": "Divisão Blindada Pesada",
        "descricao": "Divisão de elite (6 Infantaria Motorizada, 4 Tanques Pesados + Suportes) com alto poder de fogo e piercing.",
        "composicao": {"motorizada": 6, "tanque_pesado": 4, "engenharia": 1, "antiaerea_suporte": 1},
        "entrenchment": 8,
        "supply": 1.0,
    },
}


def _validar_composicao(composicao, rotulo="divisão"):
    """Valida e limpa um dicionário de composição de batalhões/suportes."""
    if not composicao or not isinstance(composicao, dict):
        raise ValueError(f"Informe pelo menos 1 batalhão de combate para a {rotulo}.")

    limpa = {}
    for chave, qtd in composicao.items():
        if chave not in BATALHOES:
            raise ValueError(f"Unidade desconhecida na {rotulo}: '{chave}'.")
        if qtd < 0:
            raise ValueError(f"Quantidade inválida ({qtd}) para '{chave}' na {rotulo}: use valores >= 0.")
        if qtd > 0:
            limpa[chave] = int(qtd)

    st = stats_divisao(limpa)
    if st["batalhoes"] > MAX_BATALHOES:
        raise ValueError(f"A {rotulo} excede o limite de {MAX_BATALHOES} batalhões de combate.")
    if st["suportes"] > MAX_SUPORTE:
        raise ValueError(f"A {rotulo} excede o limite de {MAX_SUPORTE} companhias de suporte.")
    if st["largura"] > LARGURA_MAXIMA:
        raise ValueError(f"A largura de combate da {rotulo} ({st['largura']}) excede o máximo permitido ({LARGURA_MAXIMA}).")
    return limpa


def _fort_efetivo(fort_level, direcoes_ataque):
    """
    No HOI4, cada direção extra de ataque (flanqueamento) reduz o nível efetivo
    do forte inimigo em 1 (mínimo 1 se houver fortificação).
    """
    if fort_level <= 0:
        return 0
    return max(1, int(fort_level) - (int(direcoes_ataque) - 1))


def _stats_defensores(inimigo, def_supply=None, def_entrenchment=None, def_nivel=1, composicao_inimiga=None):
    """Retorna a lista de dicionários de stats de defensor para um perfil, 'misto' ou 'personalizado'."""
    if inimigo == "personalizado":
        limpa = _validar_composicao(composicao_inimiga, rotulo="divisão inimiga")
        s = stats_divisao(limpa, nivel=def_nivel)
        supply_usado = 1.0 if def_supply is None else round(float(def_supply), 2)
        entr_usado = 5 if def_entrenchment is None else int(def_entrenchment)
        return [{
            "def_defense": round(s["defense"], 2),
            "def_soft_attack": round(s["soft_attack"], 2),
            "def_hard_attack": round(s["hard_attack"], 2),
            "def_org": round(s["org"], 2),
            "def_armor": round(s["armor"], 2),
            "def_hardness": round(s["hardness"], 2),
            "def_piercing": round(s["piercing"], 2),
            "def_entrenchment": entr_usado,
            "def_supply": supply_usado,
        }]

    if inimigo == "misto":
        chaves = list(INIMIGOS_PADRAO)
    elif inimigo in INIMIGOS_PADRAO:
        chaves = [inimigo]
    else:
        validos = list(INIMIGOS_PADRAO) + ["misto", "personalizado"]
        raise ValueError(f"Inimigo inválido: '{inimigo}'. Use um de {validos}.")

    defensores = []
    for chave in chaves:
        perfil = INIMIGOS_PADRAO[chave]
        s = stats_divisao(perfil["composicao"], nivel=def_nivel)
        supply_usado = perfil["supply"] if def_supply is None else round(float(def_supply), 2)
        entr_usado = perfil["entrenchment"] if def_entrenchment is None else int(def_entrenchment)
        defensores.append({
            "def_defense": round(s["defense"], 2),
            "def_soft_attack": round(s["soft_attack"], 2),
            "def_hard_attack": round(s["hard_attack"], 2),
            "def_org": round(s["org"], 2),
            "def_armor": round(s["armor"], 2),
            "def_hardness": round(s["hardness"], 2),
            "def_piercing": round(s["piercing"], 2),
            "def_entrenchment": entr_usado,
            "def_supply": supply_usado,
        })
    return defensores


def _nome_inimigo(inimigo, composicao_inimiga=None):
    if inimigo == "misto":
        return "Inimigo Misto (Todos os perfis)"
    if inimigo == "personalizado":
        limpa = _validar_composicao(composicao_inimiga, rotulo="divisão inimiga")
        resumo = ", ".join(_formatar_composicao_lista(limpa))
        return f"Inimigo Personalizado ({resumo})"
    return INIMIGOS_PADRAO[inimigo]["nome"]


def _montar_cenario(
    composicao,
    defensor,
    terreno,
    fort_level_efetivo,
    cas_support,
    def_cas_support=0,
    atk_supply=1.0,
    atk_planning=0.0,
    rio="nenhum",
    atk_nivel=1,
    air_superiority=0.0,
):
    """Converte uma composição de divisão + contexto de batalha nas 24 features do modelo."""
    atk = stats_divisao(composicao, nivel=atk_nivel)
    t_mod = terreno_efetivo(composicao, terreno, fort_level=fort_level_efetivo, rio=rio)
    return {
        "atk_soft_attack": round(atk["soft_attack"], 2),
        "atk_hard_attack": round(atk["hard_attack"], 2),
        "atk_breakthrough": round(atk["breakthrough"], 2),
        "atk_org": round(atk["org"], 2),
        "atk_armor": round(atk["armor"], 2),
        "atk_piercing": round(atk["piercing"], 2),
        "atk_hardness": round(atk["hardness"], 2),
        "atk_air_attack": round(atk["air_attack"], 2),
        "atk_supply": round(float(atk_supply), 2),
        "atk_planning": round(float(atk_planning), 2),
        **defensor,
        "terrain_mod": round(t_mod, 3),
        "fort_level": int(fort_level_efetivo),
        "air_superiority": round(float(air_superiority), 2),
        "cas_support": int(cas_support),
        "def_cas_support": int(def_cas_support),
    }


def _gerar_bases_combate(largura_maxima, terreno=None, rio="nenhum", largura_minima_override=None):
    """
    Gera um conjunto abrangente de composições de combate válidas próximas à largura desejada,
    sem filtros manuais por terreno ou rio: todos os 9 batalhões de combate competem livremente
    para que o próprio modelo XGBoost escolha quem tem melhor desempenho pelos seus modificadores
    reais de terreno, rio, organização, blindagem e custo.
    """
    largura_minima = max(6, largura_maxima - 3) if largura_minima_override is None else max(1, largura_minima_override)
    bases_unicas = {}

    def registrar(comp):
        limpa = {k: v for k, v in comp.items() if v > 0}
        if not limpa:
            return
        total = sum(limpa.values())
        largura = sum(int(BATALHOES_COMBATE[k]["largura"]) * v for k, v in limpa.items())
        if 0 < total <= MAX_BATALHOES and largura_minima <= largura <= largura_maxima:
            chave = tuple(sorted(limpa.items()))
            bases_unicas[chave] = limpa

    # Todos os batalhões competem livremente em qualquer terreno/rio — decisão 100% guiada pela IA
    inf_tipos = ["infantaria", "motorizada", "alpinistas", "fuzileiros"]
    apoio_tipos = ["artilharia", "antitanque", "tanque_leve", "tanque_medio", "tanque_pesado"]
    permitidos = inf_tipos + apoio_tipos

    # 1. Divisões puras (1 tipo)
    for tipo in permitidos:
        w = int(BATALHOES_COMBATE[tipo]["largura"])
        max_q = min(MAX_BATALHOES, largura_maxima // w)
        for q in range(max(1, largura_minima // w), max_q + 1):
            registrar({tipo: q})

    # 2. Pares: base de infantaria/motorizada/especialista + 1 tipo de apoio/blindado
    for inf in inf_tipos:
        w_inf = int(BATALHOES_COMBATE[inf]["largura"])
        for outro in apoio_tipos:
            w_out = int(BATALHOES_COMBATE[outro]["largura"])
            max_out = min(MAX_BATALHOES, largura_maxima // w_out)
            for q_out in range(1, max_out + 1):
                restante = largura_maxima - q_out * w_out
                max_inf = min(MAX_BATALHOES - q_out, restante // w_inf)
                if max_inf >= 1:
                    registrar({inf: max_inf, outro: q_out})
                    if max_inf >= 2:
                        registrar({inf: max_inf - 1, outro: q_out})

    # 3. Trios estratégicos: base de infantaria + 2 tipos complementares permitidos
    pares_extras = [
        (t1, t2)
        for t1, t2 in [
            ("artilharia", "antitanque"),
            ("artilharia", "tanque_leve"),
            ("artilharia", "tanque_medio"),
            ("artilharia", "tanque_pesado"),
            ("tanque_leve", "antitanque"),
            ("tanque_medio", "antitanque"),
            ("tanque_pesado", "antitanque"),
        ]
        if t1 in apoio_tipos and t2 in apoio_tipos
    ]
    for inf in inf_tipos:
        w_inf = int(BATALHOES_COMBATE[inf]["largura"])
        for t1, t2 in pares_extras:
            w1 = int(BATALHOES_COMBATE[t1]["largura"])
            w2 = int(BATALHOES_COMBATE[t2]["largura"])
            max_q1 = min(10, largura_maxima // w1)
            max_q2 = min(8, largura_maxima // w2)
            for q1 in range(1, max_q1 + 1):
                for q2 in range(1, max_q2 + 1):
                    restante = largura_maxima - (q1 * w1 + q2 * w2)
                    if restante < w_inf:
                        continue
                    q_inf = min(MAX_BATALHOES - q1 - q2, restante // w_inf)
                    if q_inf >= 1:
                        registrar({inf: q_inf, t1: q1, t2: q2})

    return list(bases_unicas.values())


def _avaliar_candidatas(
    composicoes,
    defensores,
    terreno,
    fort_level_efetivo,
    cas_support,
    def_cas_support,
    atk_supply,
    atk_planning,
    rio="nenhum",
    atk_nivel=1,
    air_superiority=0.0,
):
    """Avalia uma lista de composições em lote contra um ou mais defensores."""
    cenarios = []
    for comp in composicoes:
        for df in defensores:
            cenarios.append(
                _montar_cenario(
                    comp, df, terreno, fort_level_efetivo, cas_support,
                    def_cas_support, atk_supply, atk_planning, rio=rio, atk_nivel=atk_nivel,
                    air_superiority=air_superiority,
                )
            )

    probs = prever_lote(cenarios)
    n_def = len(defensores)

    resultados = []
    for idx, comp in enumerate(composicoes):
        fatia = probs[idx * n_def : (idx + 1) * n_def]
        prob_media = sum(fatia) / n_def
        st = stats_divisao(comp, nivel=atk_nivel)
        resultados.append({
            "composicao": comp,
            "chance_vitoria": prob_media,
            "stats": st,
            "terrain_mod": terreno_efetivo(comp, terreno, fort_level=fort_level_efetivo, rio=rio),
        })
    return resultados


def _formatar_composicao_lista(composicao):
    """Formata o dicionário em lista legível (compatível com o Division Designer do front-end)."""
    itens = []
    combate = [(k, v) for k, v in composicao.items() if v > 0 and BATALHOES[k]["tipo"] == "combate"]
    combate.sort(key=lambda x: (-x[1], BATALHOES[x[0]]["nome"]))
    for chave, qtd in combate:
        itens.append(f"{qtd}x {BATALHOES[chave]['nome']}")

    suporte = [(k, v) for k, v in composicao.items() if v > 0 and BATALHOES[k]["tipo"] == "suporte"]
    for chave, _ in suporte:
        itens.append(f"1x {BATALHOES[chave]['nome']}")

    return itens


def _gerar_explicacoes(
    item,
    terreno,
    fort_level,
    fort_efetivo,
    direcoes_ataque,
    cas_support,
    def_cas_support,
    defensores,
    rio="nenhum",
    atk_supply=1.0,
    def_supply=1.0,
    atk_planning=0.0,
    orcamento_ic=None,
    atk_nivel=1,
    def_nivel=1,
    air_superiority=0.0,
):
    """Gera explicações estratégicas curtas baseadas nos números reais da divisão."""
    comp = item["composicao"]
    st = item["stats"]
    explicacoes = []

    nome_t = TERRENOS_INFO[terreno]["nome"]

    if comp.get("alpinistas", 0) > 0 and terreno in ("colina", "montanha"):
        bonus = int(BATALHOES["alpinistas"]["ataque_terreno"][terreno] * 100)
        explicacoes.append(f"Alpinistas aproveitam +{bonus}% de ataque em {nome_t} e alta organização (70).")
    elif comp.get("fuzileiros", 0) > 0 and terreno == "pantano":
        explicacoes.append("Fuzileiros somam +30% no Pântano (-40% base + 30% = apenas -10% de penalidade) com alta organização (70).")
    elif comp.get("motorizada", 0) > 0:
        explicacoes.append("Infantaria Motorizada acompanha blindados com mais breakthrough (5.0) e hardness (10%) mantendo org 60.")
    elif terreno == "urbano" and comp.get("artilharia", 0) > 0:
        explicacoes.append("Em combate Urbano (-30%), Infantaria e Artilharia não sofrem penalidade extra (tanques perdem -40% a -50%).")
    elif terreno == "selva":
        explicacoes.append("Na Selva (-30% base e 20% de atrito), infantaria evita as penalidades severas de blindados (-30% a -60%).")

    if rio != "nenhum":
        nome_rio = RIOS_INFO[rio]["nome"]
        pen_rio = int(RIOS_INFO[rio]["penalidade_ataque"] * 100)
        if comp.get("fuzileiros", 0) > 0:
            explicacoes.append(
                f"Travessia de {nome_rio} ({pen_rio}% base): Fuzileiros somam +30% no rio, reduzindo drasticamente a penalidade."
            )
        else:
            explicacoes.append(f"Travessia de {nome_rio} aplica {pen_rio}% de penalidade base de ataque.")

    if fort_level > 0:
        if direcoes_ataque > 1 and fort_efetivo < fort_level:
            explicacoes.append(
                f"Flanqueamento por {direcoes_ataque} direções reduz a fortificação efetiva de nível {fort_level} para nível {fort_efetivo}."
            )
        quebra_fortes = [BATALHOES[k]["nome"] for k, v in comp.items() if v > 0 and BATALHOES[k]["ataque_forte"] > 0]
        if quebra_fortes:
            explicacoes.append(
                f"Contra fortificação (efetivo {fort_efetivo}), {', '.join(quebra_fortes)} somam bônus contra fortes (+10%)."
            )

    if atk_planning > 0:
        explicacoes.append(
            f"Barra de Planejamento em +{int(round(atk_planning * 100))}% aumenta tanto o ataque efetivo quanto o breakthrough."
        )

    piercing_medio_def = sum(d["def_piercing"] for d in defensores) / len(defensores)
    armor_medio_def = sum(d["def_armor"] for d in defensores) / len(defensores)
    hardness_medio_def = sum(d["def_hardness"] for d in defensores) / len(defensores)

    if st["armor"] > piercing_medio_def and st["hardness"] > 0.3:
        explicacoes.append(
            f"Blindagem ({st['armor']:.1f}) supera o piercing inimigo ({piercing_medio_def:.1f}), ativando +50% de dano blindado."
        )

    if armor_medio_def > 0 and hardness_medio_def > 0.3:
        if st["piercing"] >= armor_medio_def:
            explicacoes.append(
                f"Piercing aliado ({st['piercing']:.1f}) perfura a blindagem inimiga ({armor_medio_def:.1f}), evitando redução de -50% no dano."
            )
        else:
            explicacoes.append(
                f"Atenção: piercing aliado ({st['piercing']:.1f}) não fura a blindagem inimiga ({armor_medio_def:.1f}), causando -50% de dano (adicione Antitanque)."
            )
    elif comp.get("antitanque", 0) > 0 or comp.get("antitanque_suporte", 0) > 0 or comp.get("antiaerea_suporte", 0) > 0:
        explicacoes.append(f"Piercing elevado ({st['piercing']:.1f}) ajuda a perfurar divisões inimigas blindadas.")

    if air_superiority > 0.05:
        pen_def = int(round(35 * air_superiority))
        explicacoes.append(
            f"Superioridade Aérea Aliada (Ar Verde +{int(round(air_superiority * 100))}%) reduz a Defesa inimiga em -{pen_def}%, gerando mais acertos críticos de organização."
        )
    elif air_superiority < -0.05:
        pen_brk = int(round(35 * abs(air_superiority)))
        if st["air_attack"] > 0:
            explicacoes.append(
                f"Ar Vermelho inimigo ({int(round(air_superiority * 100))}%): penalidade base de -{pen_brk}% no Breakthrough parcialmente mitigada pela Antiaérea."
            )
        else:
            explicacoes.append(
                f"Atenção: Ar Vermelho inimigo ({int(round(air_superiority * 100))}%) reduz o Breakthrough aliado em -{pen_brk}%."
            )

    if cas_support == 1:
        explicacoes.append("Suporte Aéreo Próximo (CAS) aliado amplifica o ataque em +25% e causa dano direto extra na organização inimiga.")

    if def_cas_support == 1:
        if st["air_attack"] > 0:
            explicacoes.append(
                f"Companhia Antiaérea (air_attack {st['air_attack']:.1f}) reduz em até 75% o dano e o bônus do CAS inimigo."
            )
        else:
            explicacoes.append("Atenção: o inimigo possui CAS ativo (+25% ataque defensivo + dano direto de organização sem Antiaérea).")

    if atk_supply < 0.99 or def_supply < 0.99:
        explicacoes.append(
            f"Suprimento em combate: Aliado {int(round(atk_supply * 100))}% vs Inimigo {int(round(def_supply * 100))}%."
        )

    if atk_nivel != def_nivel:
        explicacoes.append(
            f"Equipamento tecnológico: Aliado {NIVEIS_EQUIPAMENTO[atk_nivel]} vs Inimigo {NIVEIS_EQUIPAMENTO[def_nivel]}."
        )

    if orcamento_ic is not None:
        if st["custo_ic"] <= orcamento_ic:
            explicacoes.append(f"Template respeita o teto de orçamento industrial configurado (máx. {int(orcamento_ic)} IC).")
        else:
            explicacoes.append(
                f"Atenção: nenhuma composição válida coube em {int(orcamento_ic)} IC; exibindo a opção mais econômica encontrada ({st['custo_ic']:.0f} IC)."
            )

    explicacoes.append(
        f"Largura {st['largura']} (org {st['org']:.1f}) com modificador efetivo de terreno {item['terrain_mod']:.2f} e custo de {st['custo_ic']:.0f} IC."
    )
    return explicacoes


def _serializar_opcao(
    item,
    terreno,
    fort_level,
    fort_efetivo,
    direcoes_ataque,
    cas_support,
    def_cas_support,
    defensores,
    rio="nenhum",
    atk_supply=1.0,
    def_supply=1.0,
    atk_planning=0.0,
    orcamento_ic=None,
    atk_nivel=1,
    def_nivel=1,
    air_superiority=0.0,
):
    st = item["stats"]
    prob = item["chance_vitoria"]
    return {
        "composicao": _formatar_composicao_lista(item["composicao"]),
        "composicao_detalhada": item["composicao"],
        "chance_vitoria": round(prob * 100, 1),
        "classe_prevista": 1 if prob >= 0.5 else 0,
        "resultado": "Vitória" if prob >= 0.5 else "Derrota",
        "terrain_mod_efetivo": round(item["terrain_mod"], 3),
        "status": {
            "largura": st["largura"],
            "batalhoes": st["batalhoes"],
            "suportes": st["suportes"],
            "organizacao": round(st["org"], 1),
            "soft_attack": round(st["soft_attack"], 1),
            "hard_attack": round(st["hard_attack"], 1),
            "breakthrough": round(st["breakthrough"], 1),
            "defense": round(st["defense"], 1),
            "armor": round(st["armor"], 1),
            "piercing": round(st["piercing"], 1),
            "air_attack": round(st["air_attack"], 1),
            "hardness": round(st["hardness"] * 100, 1),
            "custo_ic": round(st["custo_ic"], 0),
        },
        "explicacoes": _gerar_explicacoes(
            item, terreno, fort_level, fort_efetivo, direcoes_ataque,
            cas_support, def_cas_support, defensores,
            rio=rio, atk_supply=atk_supply, def_supply=def_supply,
            atk_planning=atk_planning, orcamento_ic=orcamento_ic,
            atk_nivel=atk_nivel, def_nivel=def_nivel,
            air_superiority=air_superiority,
        ),
    }


def _validar_parametros_comuns(
    terreno, rio, fort_level, permitir_fortes_avancados, direcoes_ataque,
    atk_supply, def_supply, atk_planning, def_entrenchment,
    atk_nivel=1, def_nivel=1, air_superiority=0.0,
):
    if terreno not in TERRENOS:
        raise ValueError(f"Terreno inválido: '{terreno}'. Use um de {list(TERRENOS)}.")
    if rio not in RIOS_INFO:
        raise ValueError(f"Tipo de rio inválido: '{rio}'. Use um de {list(RIOS_INFO)}.")
    if atk_nivel not in NIVEIS_EQUIPAMENTO or def_nivel not in NIVEIS_EQUIPAMENTO:
        raise ValueError("atk_nivel e def_nivel devem ser 1, 2 ou 3.")
    max_forte = MAX_FORTE_AVANCADO if permitir_fortes_avancados else TERRENOS_INFO[terreno]["max_forte"]
    if not (0 <= fort_level <= max_forte):
        raise ValueError(
            f"fort_level deve estar entre 0 e {max_forte} em {TERRENOS_INFO[terreno]['nome']} "
            "(ative 'permitir_fortes_avancados' para permitir até nível 10)."
        )
    if not (1 <= direcoes_ataque <= 4):
        raise ValueError("direcoes_ataque deve estar entre 1 e 4.")
    if not (0.3 <= atk_supply <= 1.0) or not (0.3 <= def_supply <= 1.0):
        raise ValueError("atk_supply e def_supply devem estar entre 0.30 (30%) e 1.00 (100%).")
    if not (0.0 <= atk_planning <= 0.30):
        raise ValueError("atk_planning deve estar entre 0.00 (0%) e 0.30 (30%).")
    if not (-1.0 <= air_superiority <= 1.0):
        raise ValueError("air_superiority deve estar entre -1.0 (Ar Vermelho) e 1.0 (Ar Verde).")
    if def_entrenchment is not None and not (0 <= def_entrenchment <= 25):
        raise ValueError("def_entrenchment deve estar entre 0 e 25.")


def otimizar_divisao(
    terreno="planicie",
    fort_level=0,
    largura_combate=30,
    cas_support=0,
    def_cas_support=0,
    inimigo="infantaria_artilharia",
    atk_supply=1.0,
    def_supply=1.0,
    rio="nenhum",
    permitir_fortes_avancados=False,
    direcoes_ataque=1,
    atk_planning=0.0,
    def_entrenchment=None,
    orcamento_ic=None,
    atk_nivel=1,
    def_nivel=1,
    composicao_inimiga=None,
    air_superiority=0.0,
):
    """
    Busca a melhor divisão atacante para os parâmetros fornecidos.
    Retorna a divisão mais eficaz ('recomendada') e uma alternativa de melhor
    custo-benefício industrial ('custo_beneficio').
    """
    _validar_parametros_comuns(
        terreno, rio, fort_level, permitir_fortes_avancados, direcoes_ataque,
        atk_supply, def_supply, atk_planning, def_entrenchment,
        atk_nivel=atk_nivel, def_nivel=def_nivel, air_superiority=air_superiority,
    )
    if not (6 <= largura_combate <= LARGURA_MAXIMA):
        raise ValueError(f"largura_combate deve estar entre 6 e {LARGURA_MAXIMA}.")
    if orcamento_ic is not None and orcamento_ic < 200:
        raise ValueError("orcamento_ic deve ser no mínimo 200 IC (ou None para sem limite).")

    atk_supply_val = round(float(atk_supply), 2)
    def_supply_val = round(float(def_supply), 2)
    atk_planning_val = round(float(atk_planning), 2)
    air_sup_val = round(float(air_superiority), 2)
    fort_ef = _fort_efetivo(fort_level, direcoes_ataque)
    defensores = _stats_defensores(
        inimigo,
        def_supply=def_supply_val,
        def_entrenchment=def_entrenchment,
        def_nivel=def_nivel,
        composicao_inimiga=composicao_inimiga,
    )

    # Fase 1: avalia todas as bases de combate sem companhias de suporte
    bases = _gerar_bases_combate(largura_combate, terreno, rio=rio)
    orcamento_estourado = False
    if orcamento_ic is not None:
        bases_no_orcamento = [b for b in bases if stats_divisao(b, nivel=atk_nivel)["custo_ic"] <= orcamento_ic]
        if not bases_no_orcamento:
            # Tenta larguras menores (até 1 batalhão) para respeitar o orçamento configurado
            bases_menores = _gerar_bases_combate(largura_combate, terreno, rio=rio, largura_minima_override=2)
            bases_no_orcamento = [b for b in bases_menores if stats_divisao(b, nivel=atk_nivel)["custo_ic"] <= orcamento_ic]
        if bases_no_orcamento:
            bases = bases_no_orcamento
        else:
            # Mesmo a menor divisão válida excede o teto: mantém apenas as opções mais baratas possíveis
            orcamento_estourado = True
            todas = _gerar_bases_combate(largura_combate, terreno, rio=rio, largura_minima_override=2)
            todas.sort(key=lambda b: stats_divisao(b, nivel=atk_nivel)["custo_ic"])
            bases = todas[:10]

    avaliadas_base = _avaliar_candidatas(
        bases, defensores, terreno, fort_ef, cas_support, def_cas_support,
        atk_supply_val, atk_planning_val, rio=rio, atk_nivel=atk_nivel,
        air_superiority=air_sup_val,
    )

    top_vitoria = sorted(avaliadas_base, key=lambda x: (-x["chance_vitoria"], x["stats"]["custo_ic"]))[:20]
    top_eficiencia = sorted(
        avaliadas_base,
        key=lambda x: (-(x["chance_vitoria"] ** 2) / max(100.0, x["stats"]["custo_ic"]), -x["chance_vitoria"]),
    )[:12]

    selecionadas_map = {}
    for item in top_vitoria + top_eficiencia:
        chave = tuple(sorted(item["composicao"].items()))
        selecionadas_map[chave] = item["composicao"]

    # Fase 2: testa todas as combinações de companhias de suporte (2^5 = 32) nas bases selecionadas,
    # deixando o modelo XGBoost decidir livremente quais suportes maximizam a chance de vitória.
    chaves_suporte = list(COMPANHIAS_SUPORTE)
    candidatas_finais = []
    for base_comp in selecionadas_map.values():
        for combo in product([0, 1], repeat=len(chaves_suporte)):
            comp = dict(base_comp)
            for sup_nome, ativo in zip(chaves_suporte, combo):
                if ativo:
                    comp[sup_nome] = 1
            if orcamento_ic is not None and stats_divisao(comp, nivel=atk_nivel)["custo_ic"] > orcamento_ic:
                continue
            candidatas_finais.append(comp)

    if not candidatas_finais:
        candidatas_finais = list(selecionadas_map.values())

    avaliadas_finais = _avaliar_candidatas(
        candidatas_finais, defensores, terreno, fort_ef, cas_support, def_cas_support,
        atk_supply_val, atk_planning_val, rio=rio, atk_nivel=atk_nivel,
        air_superiority=air_sup_val,
    )

    if orcamento_estourado:
        # Quando nada coube no orçamento, prioriza o menor custo IC possível
        recomendada = min(avaliadas_finais, key=lambda x: (x["stats"]["custo_ic"], -x["chance_vitoria"]))
        custo_beneficio = recomendada
    else:
        # Recomendada: guiada diretamente pela maior probabilidade prevista pela IA (desempate por IC só em empate exato <= 0.05 p.p.)
        melhor_prob = max(x["chance_vitoria"] for x in avaliadas_finais)
        empate_tecnico = [x for x in avaliadas_finais if x["chance_vitoria"] >= melhor_prob - 0.0005]
        recomendada = min(empate_tecnico, key=lambda x: (x["stats"]["custo_ic"], -x["chance_vitoria"]))

        limiar_cb = max(0.0, melhor_prob - 0.10)
        candidatas_cb = [x for x in avaliadas_finais if x["chance_vitoria"] >= limiar_cb] or [recomendada]
        custo_beneficio = min(candidatas_cb, key=lambda x: (x["stats"]["custo_ic"], -x["chance_vitoria"]))

    nome_inimigo = _nome_inimigo(inimigo, composicao_inimiga=composicao_inimiga)

    return {
        "parametros": {
            "terreno": terreno,
            "rio": rio,
            "fort_level": fort_level,
            "fort_efetivo": fort_ef,
            "direcoes_ataque": direcoes_ataque,
            "largura_combate": largura_combate,
            "air_superiority": air_sup_val,
            "cas_support": cas_support,
            "def_cas_support": def_cas_support,
            "atk_supply": atk_supply_val,
            "def_supply": def_supply_val,
            "atk_planning": atk_planning_val,
            "def_entrenchment": def_entrenchment,
            "orcamento_ic": orcamento_ic,
            "atk_nivel": atk_nivel,
            "def_nivel": def_nivel,
            "inimigo": inimigo,
            "inimigo_nome": nome_inimigo,
            "candidatas_avaliadas": len(bases) + len(candidatas_finais),
        },
        "recomendada": _serializar_opcao(
            recomendada, terreno, fort_level, fort_ef, direcoes_ataque,
            cas_support, def_cas_support, defensores,
            rio=rio, atk_supply=atk_supply_val, def_supply=def_supply_val,
            atk_planning=atk_planning_val, orcamento_ic=orcamento_ic,
            atk_nivel=atk_nivel, def_nivel=def_nivel,
            air_superiority=air_sup_val,
        ),
        "custo_beneficio": _serializar_opcao(
            custo_beneficio, terreno, fort_level, fort_ef, direcoes_ataque,
            cas_support, def_cas_support, defensores,
            rio=rio, atk_supply=atk_supply_val, def_supply=def_supply_val,
            atk_planning=atk_planning_val, orcamento_ic=orcamento_ic,
            atk_nivel=atk_nivel, def_nivel=def_nivel,
            air_superiority=air_sup_val,
        ),
    }


def simular_divisao(
    composicao,
    terreno="planicie",
    fort_level=0,
    cas_support=0,
    def_cas_support=0,
    inimigo="infantaria_artilharia",
    atk_supply=1.0,
    def_supply=1.0,
    rio="nenhum",
    permitir_fortes_avancados=False,
    direcoes_ataque=1,
    atk_planning=0.0,
    def_entrenchment=None,
    atk_nivel=1,
    def_nivel=1,
    composicao_inimiga=None,
    air_superiority=0.0,
):
    """
    Modo Simulador Manual (1x1): avalia uma divisão montada diretamente pelo usuário
    contra o perfil inimigo (ou divisão inimiga personalizada) e condições escolhidas.
    """
    _validar_parametros_comuns(
        terreno, rio, fort_level, permitir_fortes_avancados, direcoes_ataque,
        atk_supply, def_supply, atk_planning, def_entrenchment,
        atk_nivel=atk_nivel, def_nivel=def_nivel, air_superiority=air_superiority,
    )

    limpa = _validar_composicao(composicao, rotulo="divisão atacante")
    st = stats_divisao(limpa, nivel=atk_nivel)

    atk_supply_val = round(float(atk_supply), 2)
    def_supply_val = round(float(def_supply), 2)
    atk_planning_val = round(float(atk_planning), 2)
    air_sup_val = round(float(air_superiority), 2)
    fort_ef = _fort_efetivo(fort_level, direcoes_ataque)
    defensores = _stats_defensores(
        inimigo,
        def_supply=def_supply_val,
        def_entrenchment=def_entrenchment,
        def_nivel=def_nivel,
        composicao_inimiga=composicao_inimiga,
    )

    item = _avaliar_candidatas(
        [limpa], defensores, terreno, fort_ef, cas_support, def_cas_support,
        atk_supply_val, atk_planning_val, rio=rio, atk_nivel=atk_nivel,
        air_superiority=air_sup_val,
    )[0]

    nome_inimigo = _nome_inimigo(inimigo, composicao_inimiga=composicao_inimiga)

    return {
        "parametros": {
            "terreno": terreno,
            "rio": rio,
            "fort_level": fort_level,
            "fort_efetivo": fort_ef,
            "direcoes_ataque": direcoes_ataque,
            "largura_combate": st["largura"],
            "air_superiority": air_sup_val,
            "cas_support": cas_support,
            "def_cas_support": def_cas_support,
            "atk_supply": atk_supply_val,
            "def_supply": def_supply_val,
            "atk_planning": atk_planning_val,
            "def_entrenchment": def_entrenchment,
            "atk_nivel": atk_nivel,
            "def_nivel": def_nivel,
            "inimigo": inimigo,
            "inimigo_nome": nome_inimigo,
            "candidatas_avaliadas": 1,
        },
        "resultado": _serializar_opcao(
            item, terreno, fort_level, fort_ef, direcoes_ataque,
            cas_support, def_cas_support, defensores,
            rio=rio, atk_supply=atk_supply_val, def_supply=def_supply_val,
            atk_planning=atk_planning_val, atk_nivel=atk_nivel, def_nivel=def_nivel,
            air_superiority=air_sup_val,
        ),
    }


if __name__ == "__main__":
    import time

    t0 = time.perf_counter()
    res = otimizar_divisao(
        terreno="planicie", fort_level=4, direcoes_ataque=3, atk_planning=0.30,
        largura_combate=30, inimigo="infantaria_artilharia",
    )
    ms = (time.perf_counter() - t0) * 1000
    r = res["recomendada"]
    print(f"Planície Forte 4 (3 direções -> efetivo {res['parametros']['fort_efetivo']}) + 30% Planejamento ({ms:.0f} ms):")
    print(f"  {r['resultado']} ({r['chance_vitoria']}%) | IC {r['status']['custo_ic']:.0f} | {r['composicao']}")
    for e in r["explicacoes"]:
        print("  -", e)
