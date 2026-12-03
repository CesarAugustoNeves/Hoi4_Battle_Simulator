"""
Otimizador de divisões do HOI4 Division Optimizer.

Usa o modelo XGBoost treinado (backend/prever.py) e os stats reais extraídos do jogo
(backend/batalhoes.py) para buscar a melhor composição de batalhões de combate e
companhias de suporte para um cenário de batalha.
"""

from itertools import product

from backend.batalhoes import (
    BATALHOES,
    BATALHOES_COMBATE,
    COMPANHIAS_SUPORTE,
    LARGURA_MAXIMA,
    MAX_BATALHOES,
    MAX_FORTE_AVANCADO,
    RIOS_INFO,
    TERRENOS,
    TERRENOS_INFO,
    stats_divisao,
    terreno_efetivo,
)
from backend.prever import prever_lote


# Perfis padrão de divisões defensoras contra as quais otimizamos o ataque.
# Todos são montados com stats_divisao() a partir dos mesmos batalhões reais do jogo.
INIMIGOS_PADRAO = {
    "infantaria_entrincheirada": {
        "nome": "Infantaria Entrincheirada",
        "descricao": "Linha defensiva clássica (9 Infantaria + Engenharia), alta defesa e organização, baixo piercing.",
        "composicao": {"infantaria": 9, "engenharia": 1},
        "entrenchment": 15,
        "supply": 0.9,
    },
    "infantaria_artilharia": {
        "nome": "Infantaria + Artilharia (7/2)",
        "descricao": "Template balanceado (7 Infantaria, 2 Artilharia + Suportes) com alto poder de fogo contra infantaria.",
        "composicao": {"infantaria": 7, "artilharia": 2, "engenharia": 1, "artilharia_suporte": 1},
        "entrenchment": 12,
        "supply": 0.9,
    },
    "defesa_antitanque": {
        "nome": "Defesa Antitanque",
        "descricao": "Infantaria reforçada com Antitanque e Antiaérea, preparada para perfurar blindados.",
        "composicao": {"infantaria": 8, "artilharia": 1, "antitanque": 2, "engenharia": 1, "antiaerea_suporte": 1},
        "entrenchment": 15,
        "supply": 0.9,
    },
    "blindada": {
        "nome": "Divisão Blindada Pesada",
        "descricao": "Divisão de elite (6 Infantaria, 4 Tanques Pesados + Suportes) com alto poder de fogo e piercing.",
        "composicao": {"infantaria": 6, "tanque_pesado": 4, "engenharia": 1, "antiaerea_suporte": 1},
        "entrenchment": 8,
        "supply": 0.85,
    },
}


def _stats_defensores(inimigo, def_supply=None):
    """Retorna a lista de dicionários de stats de defensor para um perfil (ou todos no modo 'misto')."""
    if inimigo == "misto":
        chaves = list(INIMIGOS_PADRAO)
    elif inimigo in INIMIGOS_PADRAO:
        chaves = [inimigo]
    else:
        raise ValueError(f"Inimigo inválido: '{inimigo}'. Use um de {list(INIMIGOS_PADRAO) + ['misto']}.")

    defensores = []
    for chave in chaves:
        perfil = INIMIGOS_PADRAO[chave]
        s = stats_divisao(perfil["composicao"])
        supply_usado = perfil["supply"] if def_supply is None else round(float(def_supply), 2)
        defensores.append({
            "def_defense": round(s["defense"], 2),
            "def_soft_attack": round(s["soft_attack"], 2),
            "def_hard_attack": round(s["hard_attack"], 2),
            "def_org": round(s["org"], 2),
            "def_piercing": round(s["piercing"], 2),
            "def_entrenchment": perfil["entrenchment"],
            "def_supply": supply_usado,
        })
    return defensores


def _montar_cenario(composicao, defensor, terreno, fort_level, cas_support, def_cas_support=0, atk_supply=0.9, rio="nenhum"):
    """Converte uma composição de divisão + contexto de batalha nas 19 features do modelo."""
    atk = stats_divisao(composicao)
    t_mod = terreno_efetivo(composicao, terreno, fort_level=fort_level, rio=rio)
    return {
        "atk_soft_attack": round(atk["soft_attack"], 2),
        "atk_hard_attack": round(atk["hard_attack"], 2),
        "atk_breakthrough": round(atk["breakthrough"], 2),
        "atk_org": round(atk["org"], 2),
        "atk_armor": round(atk["armor"], 2),
        "atk_hardness": round(atk["hardness"], 2),
        "atk_air_attack": round(atk["air_attack"], 2),
        "atk_supply": atk_supply,
        **defensor,
        "terrain_mod": round(t_mod, 3),
        "fort_level": int(fort_level),
        "cas_support": int(cas_support),
        "def_cas_support": int(def_cas_support),
    }


def _gerar_bases_combate(largura_maxima, terreno, rio="nenhum"):
    """
    Gera um conjunto abrangente de composições de combate válidas próximas à largura desejada,
    respeitando regras práticas de doutrina do HOI4:
      - Forças Especiais entram apenas no seu terreno/situação (Alpinistas em colina/montanha,
        Fuzileiros em pântano ou travessia de rio), respeitando o limite de Forças Especiais;
      - Blindados não são recomendados em Montanha, Pântano e Selva; Tanque Pesado também não
        entra em Rio Grande (-60% rio - 40% tanque pesado = -100%).
    """
    largura_minima = max(6, largura_maxima - 3)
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

    # Base de infantaria permitida para o terreno/rio (respeita Special Forces Cap)
    inf_tipos = ["infantaria"]
    if terreno in ("colina", "montanha"):
        inf_tipos.append("alpinistas")
    if terreno == "pantano" or rio in ("pequeno", "grande"):
        inf_tipos.append("fuzileiros")

    # Apoio de fogo e blindados permitidos para o terreno
    if terreno in ("montanha", "pantano", "selva"):
        apoio_tipos = ["artilharia", "antitanque"]
    elif terreno in ("floresta", "urbano") or rio == "grande":
        apoio_tipos = ["artilharia", "antitanque", "tanque_leve", "tanque_medio"]
    else:
        # Planície, Deserto e Colina
        apoio_tipos = ["artilharia", "antitanque", "tanque_leve", "tanque_medio", "tanque_pesado"]

    permitidos = inf_tipos + apoio_tipos

    # 1. Divisões puras (1 tipo)
    for tipo in permitidos:
        w = int(BATALHOES_COMBATE[tipo]["largura"])
        max_q = min(MAX_BATALHOES, largura_maxima // w)
        for q in range(max(1, largura_minima // w), max_q + 1):
            registrar({tipo: q})

    # 2. Pares: base de infantaria/especialista + 1 tipo de apoio/blindado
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

    # 3. Trios estratégicos: base de infantaria/especialista + 2 tipos complementares permitidos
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


def _avaliar_candidatas(composicoes, defensores, terreno, fort_level, cas_support, def_cas_support, atk_supply, rio="nenhum"):
    """Avalia uma lista de composições em lote contra um ou mais defensores."""
    cenarios = []
    for comp in composicoes:
        for df in defensores:
            cenarios.append(_montar_cenario(comp, df, terreno, fort_level, cas_support, def_cas_support, atk_supply, rio=rio))

    probs = prever_lote(cenarios)
    n_def = len(defensores)

    resultados = []
    for idx, comp in enumerate(composicoes):
        fatia = probs[idx * n_def : (idx + 1) * n_def]
        prob_media = sum(fatia) / n_def
        st = stats_divisao(comp)
        resultados.append({
            "composicao": comp,
            "chance_vitoria": prob_media,
            "stats": st,
            "terrain_mod": terreno_efetivo(comp, terreno, fort_level=fort_level, rio=rio),
        })
    return resultados


def _formatar_composicao_lista(composicao):
    """Formata o dicionário em lista legível (compatível com o Division Designer do front-end)."""
    itens = []
    # Primeiro batalhões de combate (ordenados do maior para o menor)
    combate = [(k, v) for k, v in composicao.items() if v > 0 and BATALHOES[k]["tipo"] == "combate"]
    combate.sort(key=lambda x: (-x[1], BATALHOES[x[0]]["nome"]))
    for chave, qtd in combate:
        nome = BATALHOES[chave]["nome"]
        itens.append(f"{qtd}x {nome}")

    # Depois companhias de suporte
    suporte = [(k, v) for k, v in composicao.items() if v > 0 and BATALHOES[k]["tipo"] == "suporte"]
    for chave, _ in suporte:
        itens.append(f"1x {BATALHOES[chave]['nome']}")

    return itens


def _gerar_explicacoes(item, terreno, fort_level, cas_support, def_cas_support, defensores, rio="nenhum", atk_supply=1.0, def_supply=1.0):
    """Gera explicações estratégicas curtas baseadas nos números reais da divisão recomendada."""
    comp = item["composicao"]
    st = item["stats"]
    explicacoes = []

    nome_t = TERRENOS_INFO[terreno]["nome"]

    if comp.get("alpinistas", 0) > 0 and terreno in ("colina", "montanha"):
        bonus = int(BATALHOES["alpinistas"]["ataque_terreno"][terreno] * 100)
        explicacoes.append(f"Alpinistas aproveitam +{bonus}% de ataque em {nome_t} (reduzindo a penalidade do terreno) e alta organização (70).")
    elif comp.get("fuzileiros", 0) > 0 and terreno == "pantano":
        explicacoes.append("Fuzileiros somam +30% no Pântano (-40% base + 30% = apenas -10% de penalidade) com alta organização (70).")
    elif terreno == "urbano" and comp.get("artilharia", 0) > 0:
        explicacoes.append("Em combate Urbano (-30%), Infantaria e Artilharia não sofrem penalidade extra (enquanto tanques perdem -40% a -50%).")
    elif terreno == "selva":
        explicacoes.append("Na Selva (-30% base e 20% de atrito), infantaria evita as penalidades severas de blindados (-30% a -60%).")
    elif terreno == "deserto":
        explicacoes.append("No Deserto (0% penalidade de ataque, 15% de atrito), blindados operam sem redução ofensiva de terreno.")

    if rio != "nenhum":
        nome_rio = RIOS_INFO[rio]["nome"]
        pen_rio = int(RIOS_INFO[rio]["penalidade_ataque"] * 100)
        if comp.get("fuzileiros", 0) > 0:
            explicacoes.append(
                f"Travessia de {nome_rio} ({pen_rio}% base): Fuzileiros somam +30% no rio, reduzindo drasticamente a penalidade."
            )
        else:
            explicacoes.append(f"Travessia de {nome_rio} aplica {pen_rio}% de penalidade base de ataque (tanques/artilharia sofrem penalidade extra).")

    if fort_level > 0:
        quebra_fortes = [BATALHOES[k]["nome"] for k, v in comp.items() if v > 0 and BATALHOES[k]["ataque_forte"] > 0]
        if quebra_fortes:
            explicacoes.append(
                f"Contra fortificação nível {fort_level}, {', '.join(quebra_fortes)} somam bônus contra fortes (+10%)."
            )

    piercing_medio_def = sum(d["def_piercing"] for d in defensores) / len(defensores)
    if st["armor"] > piercing_medio_def and st["hardness"] > 0.3:
        explicacoes.append(
            f"Blindagem ({st['armor']:.1f}) supera o piercing inimigo ({piercing_medio_def:.1f}), ativando +50% de dano blindado."
        )
    elif comp.get("antitanque", 0) > 0 or comp.get("antiaerea_suporte", 0) > 0:
        explicacoes.append(f"Piercing elevado ({st['piercing']:.1f}) ajuda a conter divisões inimigas blindadas.")

    if cas_support == 1:
        explicacoes.append("Suporte Aéreo Próximo (CAS) aliado amplifica o poder ofensivo efetivo em +25%.")

    if def_cas_support == 1:
        if st["air_attack"] > 0:
            explicacoes.append(
                f"Companhia Antiaérea (air_attack {st['air_attack']:.1f}) reduz em até 75% o impacto do CAS inimigo."
            )
        else:
            explicacoes.append("Atenção: o inimigo possui CAS ativo (+25% defesa / -35% breakthrough sem Antiaérea).")

    if atk_supply < 0.99 or def_supply < 0.99:
        atk_pct = int(round(atk_supply * 100))
        def_pct = int(round(def_supply * 100))
        explicacoes.append(
            f"Suprimento em combate: Aliado {atk_pct}% vs Inimigo {def_pct}% (impacta diretamente o poder de fogo efetivo)."
        )

    explicacoes.append(
        f"Largura {st['largura']} (org {st['org']:.1f}) com modificador efetivo de terreno {item['terrain_mod']:.2f} e custo de {st['custo_ic']:.0f} IC."
    )
    return explicacoes


def _serializar_opcao(item, terreno, fort_level, cas_support, def_cas_support, defensores, rio="nenhum", atk_supply=1.0, def_supply=1.0):
    st = item["stats"]
    return {
        "composicao": _formatar_composicao_lista(item["composicao"]),
        "composicao_detalhada": item["composicao"],
        "chance_vitoria": round(item["chance_vitoria"] * 100, 1),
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
            item, terreno, fort_level, cas_support, def_cas_support, defensores,
            rio=rio, atk_supply=atk_supply, def_supply=def_supply,
        ),
    }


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
):
    """
    Busca a melhor divisão atacante para os parâmetros fornecidos.
    Retorna a divisão mais eficaz ('recomendada') e uma alternativa de melhor
    custo-benefício industrial ('custo_beneficio').
    """
    if terreno not in TERRENOS:
        raise ValueError(f"Terreno inválido: '{terreno}'. Use um de {list(TERRENOS)}.")
    if rio not in RIOS_INFO:
        raise ValueError(f"Tipo de rio inválido: '{rio}'. Use um de {list(RIOS_INFO)}.")

    max_forte = MAX_FORTE_AVANCADO if permitir_fortes_avancados else TERRENOS_INFO[terreno]["max_forte"]
    if not (0 <= fort_level <= max_forte):
        raise ValueError(
            f"fort_level deve estar entre 0 e {max_forte} em {TERRENOS_INFO[terreno]['nome']} "
            "(ative 'permitir_fortes_avancados' para permitir até nível 10)."
        )
    if not (6 <= largura_combate <= LARGURA_MAXIMA):
        raise ValueError(f"largura_combate deve estar entre 6 e {LARGURA_MAXIMA}.")
    if not (0.3 <= atk_supply <= 1.0) or not (0.3 <= def_supply <= 1.0):
        raise ValueError("atk_supply e def_supply devem estar entre 0.30 (30%) e 1.00 (100%).")

    atk_supply_val = round(float(atk_supply), 2)
    def_supply_val = round(float(def_supply), 2)
    defensores = _stats_defensores(inimigo, def_supply=def_supply_val)

    # Fase 1: avalia todas as bases de combate sem companhias de suporte
    bases = _gerar_bases_combate(largura_combate, terreno, rio=rio)
    avaliadas_base = _avaliar_candidatas(bases, defensores, terreno, fort_level, cas_support, def_cas_support, atk_supply_val, rio=rio)

    # Seleciona as top bases por vitória pura + top bases por custo-benefício (vitória / IC)
    top_vitoria = sorted(avaliadas_base, key=lambda x: (-x["chance_vitoria"], x["stats"]["custo_ic"]))[:25]
    top_eficiencia = sorted(
        avaliadas_base,
        key=lambda x: (-(x["chance_vitoria"] ** 2) / max(100.0, x["stats"]["custo_ic"]), -x["chance_vitoria"]),
    )[:15]

    selecionadas_map = {}
    for item in top_vitoria + top_eficiencia:
        chave = tuple(sorted(item["composicao"].items()))
        selecionadas_map[chave] = item["composicao"]

    # Fase 2: testa todas as combinações de companhias de suporte (2^3 = 8) nas bases selecionadas
    chaves_suporte = list(COMPANHIAS_SUPORTE)
    candidatas_finais = []
    for base_comp in selecionadas_map.values():
        for combo in product([0, 1], repeat=len(chaves_suporte)):
            comp = dict(base_comp)
            for sup_nome, ativo in zip(chaves_suporte, combo):
                if ativo:
                    comp[sup_nome] = 1
            candidatas_finais.append(comp)

    avaliadas_finais = _avaliar_candidatas(candidatas_finais, defensores, terreno, fort_level, cas_support, def_cas_support, atk_supply_val, rio=rio)

    # Recomendada: melhor chance de vitória; se houver empate técnico (diferença <= 0.5 p.p.), escolhe menor IC
    melhor_prob = max(x["chance_vitoria"] for x in avaliadas_finais)
    empate_tecnico = [x for x in avaliadas_finais if x["chance_vitoria"] >= melhor_prob - 0.005]
    recomendada = min(empate_tecnico, key=lambda x: (x["stats"]["custo_ic"], -x["chance_vitoria"]))

    # Custo-benefício: opção mais barata em IC mantendo chance competitiva (até 10 p.p. abaixo do máximo)
    # Funciona mesmo em cenários muito difíceis onde a melhor chance de vitória fica abaixo de 50%
    limiar_cb = max(0.0, melhor_prob - 0.10)
    candidatas_cb = [x for x in avaliadas_finais if x["chance_vitoria"] >= limiar_cb] or [recomendada]
    custo_beneficio = min(candidatas_cb, key=lambda x: (x["stats"]["custo_ic"], -x["chance_vitoria"]))

    nome_inimigo = "Inimigo Misto (Todos os perfis)" if inimigo == "misto" else INIMIGOS_PADRAO[inimigo]["nome"]

    return {
        "parametros": {
            "terreno": terreno,
            "rio": rio,
            "fort_level": fort_level,
            "largura_combate": largura_combate,
            "cas_support": cas_support,
            "def_cas_support": def_cas_support,
            "atk_supply": atk_supply_val,
            "def_supply": def_supply_val,
            "inimigo": inimigo,
            "inimigo_nome": nome_inimigo,
            "candidatas_avaliadas": len(bases) + len(candidatas_finais),
        },
        "recomendada": _serializar_opcao(
            recomendada, terreno, fort_level, cas_support, def_cas_support, defensores,
            rio=rio, atk_supply=atk_supply_val, def_supply=def_supply_val,
        ),
        "custo_beneficio": _serializar_opcao(
            custo_beneficio, terreno, fort_level, cas_support, def_cas_support, defensores,
            rio=rio, atk_supply=atk_supply_val, def_supply=def_supply_val,
        ),
    }


if __name__ == "__main__":
    import time

    testes = [
        ("Planície vs Infantaria+Art", dict(terreno="planicie", fort_level=0, largura_combate=30, cas_support=0, inimigo="infantaria_artilharia")),
        ("Montanha c/ Forte 3 vs Infantaria", dict(terreno="montanha", fort_level=3, largura_combate=25, cas_support=0, inimigo="infantaria_entrincheirada")),
        ("Pântano vs Infantaria", dict(terreno="pantano", fort_level=0, largura_combate=24, cas_support=0, inimigo="infantaria_entrincheirada")),
        ("Planície vs Blindada Pesada", dict(terreno="planicie", fort_level=0, largura_combate=30, cas_support=1, inimigo="blindada")),
        ("Floresta c/ Forte 2 vs Misto", dict(terreno="floresta", fort_level=2, largura_combate=30, cas_support=0, inimigo="misto")),
    ]
    for titulo, params in testes:
        t0 = time.perf_counter()
        res = otimizar_divisao(**params)
        ms = (time.perf_counter() - t0) * 1000
        rec = res["recomendada"]
        cb = res["custo_beneficio"]
        print(f"\n=== {titulo} ({ms:.0f} ms, {res['parametros']['candidatas_avaliadas']} candidatas) ===")
        print(f"  [Recomendada]     {rec['chance_vitoria']:5.1f}% | IC {rec['status']['custo_ic']:5.0f} | Org {rec['status']['organizacao']:4.1f} | {rec['composicao']}")
        print(f"  [Custo-benefício] {cb['chance_vitoria']:5.1f}% | IC {cb['status']['custo_ic']:5.0f} | Org {cb['status']['organizacao']:4.1f} | {cb['composicao']}")
        for exp in rec["explicacoes"]:
            print(f"    - {exp}")
