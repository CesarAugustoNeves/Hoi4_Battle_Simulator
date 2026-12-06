"""Testes automatizados para validar stats, simulador, modelo, otimizador e API."""

import unittest

from fastapi.testclient import TestClient

from backend.api import app
from backend.batalhoes import (
    BATALHOES,
    BATALHOES_COMBATE,
    COMPANHIAS_SUPORTE,
    LARGURA_MAXIMA,
    MAX_BATALHOES,
    MAX_SUPORTE,
    stats_divisao,
    terreno_efetivo,
)
from backend.otimizador import otimizar_divisao, simular_divisao
from backend.prever import prever, prever_lote
from dataset.Combate import simular_batalha


class TestBatalhoes(unittest.TestCase):
    def test_carregamento_unidades(self):
        self.assertEqual(len(BATALHOES_COMBATE), 9)
        self.assertEqual(len(COMPANHIAS_SUPORTE), 5)
        self.assertEqual(len(BATALHOES), 14)

    def test_regras_stats_divisao_com_suporte(self):
        comp_sem_sup = {"infantaria": 6, "tanque_pesado": 4}
        comp_com_sup = {"infantaria": 6, "tanque_pesado": 4, "engenharia": 1, "artilharia_suporte": 1}

        s_sem = stats_divisao(comp_sem_sup)
        s_com = stats_divisao(comp_com_sup)

        # Companhias de suporte têm largura 0 e não diluem hardness dos batalhões de combate
        self.assertEqual(s_sem["largura"], 20)
        self.assertEqual(s_com["largura"], 20)
        self.assertAlmostEqual(s_sem["hardness"], s_com["hardness"])
        self.assertGreater(s_com["soft_attack"], s_sem["soft_attack"])
        self.assertGreater(s_com["custo_ic"], s_sem["custo_ic"])
        self.assertEqual(s_com["suportes"], 2)

    def test_validacoes_divisao_invalida(self):
        with self.assertRaises(ValueError):
            stats_divisao({"engenharia": 1})  # sem batalhão de combate
        with self.assertRaises(ValueError):
            stats_divisao({"infantaria": 5, "engenharia": 2})  # suporte repetido
        with self.assertRaises(ValueError):
            terreno_efetivo({"infantaria": 5}, "oceano")  # terreno inválido
        with self.assertRaises(ValueError):
            simular_divisao({"infantaria": 5, "tanque_medio": -2})  # quantidade negativa

    def test_terreno_e_bonus_forte(self):
        # Fuzileiros no pântano (-40% base + 30% fuzileiros = 0.90) vs Infantaria (0.60)
        self.assertAlmostEqual(terreno_efetivo({"infantaria": 10}, "pantano"), 0.60, places=3)
        self.assertAlmostEqual(terreno_efetivo({"fuzileiros": 10}, "pantano"), 0.90, places=3)

        # Alpinistas na montanha (-50% base + 35% alpinistas = 0.85) vs Infantaria (0.50)
        self.assertAlmostEqual(terreno_efetivo({"infantaria": 10}, "montanha"), 0.50, places=3)
        self.assertAlmostEqual(terreno_efetivo({"alpinistas": 10}, "montanha"), 0.85, places=3)

        # Novos terrenos oficiais (deserto, urbano, selva)
        self.assertAlmostEqual(terreno_efetivo({"infantaria": 10}, "deserto"), 1.00, places=3)
        self.assertAlmostEqual(terreno_efetivo({"infantaria": 10}, "urbano"), 0.70, places=3)
        self.assertAlmostEqual(terreno_efetivo({"tanque_pesado": 10}, "selva"), 0.10, places=3)

        # Travessia de rio: Fuzileiros anulam Rio Pequeno (-30% + 30% = 1.00) e reduzem Rio Grande (-60% + 30% = 0.70)
        self.assertAlmostEqual(terreno_efetivo({"infantaria": 10}, "planicie", rio="pequeno"), 0.70, places=3)
        self.assertAlmostEqual(terreno_efetivo({"fuzileiros": 10}, "planicie", rio="pequeno"), 1.00, places=3)
        self.assertAlmostEqual(terreno_efetivo({"fuzileiros": 10}, "planicie", rio="grande"), 0.70, places=3)
        self.assertAlmostEqual(terreno_efetivo({"tanque_pesado": 10}, "planicie", rio="grande"), 0.10, places=3)

        # Engenharia deve aumentar modificador quando fort_level > 0
        mod_sem_eng = terreno_efetivo({"infantaria": 10}, "planicie", fort_level=3)
        mod_com_eng = terreno_efetivo({"infantaria": 10, "engenharia": 1}, "planicie", fort_level=3)
        self.assertGreater(mod_com_eng, mod_sem_eng)


class TestCombateEPrevisao(unittest.TestCase):
    def setUp(self):
        self.cenario = {
            "atk_soft_attack": 176.0, "atk_hard_attack": 57.0, "atk_breakthrough": 75.35,
            "atk_org": 40.0, "atk_armor": 35.0, "atk_piercing": 25.0, "atk_hardness": 0.45, "atk_air_attack": 0.0,
            "atk_supply": 0.9, "atk_planning": 0.0,
            "def_defense": 180.0, "def_soft_attack": 90.0, "def_hard_attack": 15.0,
            "def_org": 50.0, "def_armor": 0.0, "def_hardness": 0.0, "def_piercing": 10.0,
            "def_entrenchment": 12, "def_supply": 0.9,
            "terrain_mod": 0.9, "fort_level": 0, "air_superiority": 0.0, "cas_support": 1, "def_cas_support": 0,
        }

    def test_hardness_real_e_blindagem_defensor(self):
        # Contra defensor blindado (def_armor=35, def_hardness=0.5) sem CAS, não perfurar reduz o dano terrestre pela metade
        sem_perfurar = simular_batalha(**{**self.cenario, "cas_support": 0, "atk_piercing": 5.0, "def_armor": 35.0, "def_hardness": 0.5})
        perfurando = simular_batalha(**{**self.cenario, "cas_support": 0, "atk_piercing": 45.0, "def_armor": 35.0, "def_hardness": 0.5})
        self.assertEqual(sem_perfurar["penalidade_blindagem_defensor"], 0.5)
        self.assertEqual(perfurando["penalidade_blindagem_defensor"], 1.0)
        self.assertAlmostEqual(perfurando["dano_no_defensor"], sem_perfurar["dano_no_defensor"] * 2.0, places=4)

        # Contra alvo de alta hardness, hard_attack alto causa mais ataque efetivo do que contra alvo soft
        at_vs_soft = simular_batalha(**{**self.cenario, "atk_soft_attack": 20.0, "atk_hard_attack": 200.0, "def_hardness": 0.0})
        at_vs_hard = simular_batalha(**{**self.cenario, "atk_soft_attack": 20.0, "atk_hard_attack": 200.0, "def_hardness": 0.8})
        self.assertGreater(at_vs_hard["atk_efetivo"], at_vs_soft["atk_efetivo"])

        # Fórmula oficial 00_defines.lua: ataques acima da defesa causam 4x mais dano (40% vs 10%)
        sem_excedente = simular_batalha(**{**self.cenario, "atk_soft_attack": 100.0, "atk_hard_attack": 0.0, "def_hardness": 0.0, "def_defense": 300.0, "terrain_mod": 1.0, "atk_supply": 1.0, "def_supply": 1.0, "def_entrenchment": 0, "cas_support": 0, "atk_armor": 0.0})
        com_excedente = simular_batalha(**{**self.cenario, "atk_soft_attack": 100.0, "atk_hard_attack": 0.0, "def_hardness": 0.0, "def_defense": 0.0, "terrain_mod": 1.0, "atk_supply": 1.0, "def_supply": 1.0, "def_entrenchment": 0, "cas_support": 0, "atk_armor": 0.0})
        self.assertAlmostEqual(com_excedente["dano_no_defensor"], sem_excedente["dano_no_defensor"] * 4.0, places=4)

    def test_planejamento_aumenta_ataque_e_breakthrough(self):
        sem_plano = simular_batalha(**self.cenario)
        com_plano = simular_batalha(**{**self.cenario, "atk_planning": 0.30})
        self.assertAlmostEqual(com_plano["atk_efetivo"], sem_plano["atk_efetivo"] * 1.30, places=4)
        self.assertAlmostEqual(com_plano["atk_resistencia"], sem_plano["atk_resistencia"] * 1.30, places=4)

    def test_simular_batalha_bonus_blindagem(self):
        res = simular_batalha(**self.cenario)
        self.assertIn(res["victory"], (0, 1))
        self.assertEqual(res["multiplicador_dano_tanque"], 1.5)

    def test_cas_inimigo_e_antiaerea(self):
        sem_cas_inimigo = simular_batalha(**self.cenario)
        com_cas_sem_aa = simular_batalha(**{**self.cenario, "def_cas_support": 1, "atk_air_attack": 0.0})
        com_cas_com_aa = simular_batalha(**{**self.cenario, "def_cas_support": 1, "atk_air_attack": 15.2})

        # CAS inimigo aumenta o dano no atacante; Antiaérea reduz esse dano
        self.assertGreater(com_cas_sem_aa["dano_no_atacante"], sem_cas_inimigo["dano_no_atacante"])
        self.assertLess(com_cas_com_aa["dano_no_atacante"], com_cas_sem_aa["dano_no_atacante"])

    def test_superioridade_aerea_verde_e_vermelha(self):
        ar_neutro = simular_batalha(**{**self.cenario, "air_superiority": 0.0})
        ar_verde = simular_batalha(**{**self.cenario, "air_superiority": 1.0})
        ar_vermelho_sem_aa = simular_batalha(**{**self.cenario, "air_superiority": -1.0, "atk_air_attack": 0.0})
        ar_vermelho_com_aa = simular_batalha(**{**self.cenario, "air_superiority": -1.0, "atk_air_attack": 15.2})

        # Ar Verde reduz defesa inimiga em -35%; Ar Vermelho reduz breakthrough em -35% (mitigado por AA)
        self.assertAlmostEqual(ar_verde["def_resistencia"], ar_neutro["def_resistencia"] * 0.65, places=4)
        self.assertAlmostEqual(ar_vermelho_sem_aa["atk_resistencia"], ar_neutro["atk_resistencia"] * 0.65, places=4)
        self.assertGreater(ar_vermelho_com_aa["atk_resistencia"], ar_vermelho_sem_aa["atk_resistencia"])

        # Na simulação via IA, Ar Verde aumenta a chance de vitória e Ar Vermelho reduz
        comp = {"infantaria": 9, "artilharia": 1, "engenharia": 1, "artilharia_suporte": 1}
        sim_vermelho = simular_divisao(comp, terreno="floresta", inimigo="infantaria_padrao_1936", air_superiority=-1.0)
        sim_verde = simular_divisao(comp, terreno="floresta", inimigo="infantaria_padrao_1936", air_superiority=1.0)
        self.assertGreater(sim_verde["resultado"]["chance_vitoria"], sim_vermelho["resultado"]["chance_vitoria"])

    def test_prever_e_prever_lote(self):
        p1 = prever(self.cenario)
        lote = prever_lote([self.cenario, self.cenario])
        self.assertGreaterEqual(p1, 0.0)
        self.assertLessEqual(p1, 1.0)
        self.assertEqual(len(lote), 2)
        self.assertAlmostEqual(p1, lote[0], places=6)

    def test_prever_coluna_faltando(self):
        incompleto = dict(self.cenario)
        del incompleto["atk_org"]
        with self.assertRaises(ValueError):
            prever(incompleto)


class TestOtimizadorEAPI(unittest.TestCase):
    def test_otimizador_respeita_restricoes(self):
        res = otimizar_divisao(
            terreno="montanha",
            fort_level=2,
            largura_combate=25,
            cas_support=0,
            inimigo="infantaria_entrincheirada",
        )
        rec = res["recomendada"]
        cb = res["custo_beneficio"]

        for opcao in (rec, cb):
            st = opcao["status"]
            self.assertLessEqual(st["largura"], 25)
            self.assertLessEqual(st["largura"], LARGURA_MAXIMA)
            self.assertLessEqual(st["batalhoes"], MAX_BATALHOES)
            self.assertLessEqual(st["suportes"], MAX_SUPORTE)
            self.assertGreaterEqual(opcao["chance_vitoria"], 0.0)
            self.assertLessEqual(opcao["chance_vitoria"], 100.0)
            self.assertTrue(len(opcao["explicacoes"]) >= 1)

        self.assertLessEqual(cb["status"]["custo_ic"], rec["status"]["custo_ic"])

    def test_especialistas_por_terreno_guiados_pela_ia_e_cenario_dificil(self):
        # Pântano tem limite natural de forte nível 3; nível 4 sem flag avançada deve ser rejeitado
        with self.assertRaises(ValueError):
            otimizar_divisao(terreno="pantano", fort_level=4, largura_combate=25)

        # Cenário difícil (Pântano + Forte 4 com fortes avançados + largura 25) não deve falhar quando chance < 50%
        # Sem filtros manuais de batalhões, o próprio XGBoost escolhe Fuzileiros pelos modificadores de pântano (+30%)
        res_pantano = otimizar_divisao(
            terreno="pantano",
            fort_level=4,
            permitir_fortes_avancados=True,
            largura_combate=25,
            cas_support=1,
            inimigo="infantaria_artilharia",
        )
        comp_pantano = res_pantano["recomendada"]["composicao_detalhada"]
        self.assertGreater(comp_pantano.get("fuzileiros", 0), 0)

        # Sem filtros manuais, o próprio XGBoost escolhe Alpinistas em Montanha pelos modificadores (+35%)
        res_montanha = otimizar_divisao(
            terreno="montanha",
            fort_level=3,
            largura_combate=25,
            cas_support=0,
            inimigo="infantaria_entrincheirada",
        )
        comp_montanha = res_montanha["recomendada"]["composicao_detalhada"]
        self.assertGreater(comp_montanha.get("alpinistas", 0), 0)

        # Sem filtros manuais, o próprio XGBoost escolhe Fuzileiros em travessia de Rio Grande (+30%)
        res_rio = otimizar_divisao(
            terreno="planicie",
            rio="grande",
            largura_combate=30,
            inimigo="infantaria_entrincheirada",
        )
        comp_rio = res_rio["recomendada"]["composicao_detalhada"]
        self.assertGreater(comp_rio.get("fuzileiros", 0), 0)

    def test_suprimento_atacante_e_defensor(self):
        # Inimigo cercado (def_supply=0.30) deve dar chance muito maior ao atacante do que suprimento cheio
        res_normal = otimizar_divisao(terreno="pantano", rio="grande", largura_combate=30, atk_supply=1.0, def_supply=1.0)
        res_inimigo_cercado = otimizar_divisao(terreno="pantano", rio="grande", largura_combate=30, atk_supply=1.0, def_supply=0.3)
        res_aliado_sem_sup = otimizar_divisao(terreno="pantano", rio="grande", largura_combate=30, atk_supply=0.3, def_supply=1.0)

        self.assertGreater(res_inimigo_cercado["recomendada"]["chance_vitoria"], res_normal["recomendada"]["chance_vitoria"])
        self.assertLess(res_aliado_sem_sup["recomendada"]["chance_vitoria"], res_normal["recomendada"]["chance_vitoria"])

    def test_flanqueamento_orcamento_e_simulador_manual(self):
        # Flanqueamento por 3 direções reduz forte 4 para forte efetivo 2
        res_flank = otimizar_divisao(
            terreno="planicie", fort_level=4, direcoes_ataque=3, atk_planning=0.30,
            largura_combate=30, orcamento_ic=1000, inimigo="infantaria_artilharia",
        )
        self.assertEqual(res_flank["parametros"]["fort_efetivo"], 2)
        self.assertLessEqual(res_flank["recomendada"]["status"]["custo_ic"], 1000)

        # Simulador manual 1x1 via função e via API
        sim = simular_divisao(
            composicao={"motorizada": 8, "tanque_medio": 6, "engenharia": 1, "reconhecimento": 1},
            terreno="planicie", atk_planning=0.30, inimigo="infantaria_artilharia",
        )
        self.assertIn(sim["resultado"]["classe_prevista"], (0, 1))
        self.assertIn(sim["resultado"]["resultado"], ("Vitória", "Derrota"))
        self.assertEqual(sim["resultado"]["status"]["largura"], 28)

        client = TestClient(app)
        r_sim = client.post(
            "/api/simular",
            json={
                "composicao": {"infantaria": 7, "artilharia": 2, "engenharia": 1},
                "terreno": "planicie",
                "atk_planning": 0.20,
                "direcoes_ataque": 2,
                "fort_level": 2,
                "inimigo": "infantaria_entrincheirada",
            },
        )
        self.assertEqual(r_sim.status_code, 200)
        self.assertIn("resultado", r_sim.json())

    def test_niveis_equipamento_1_2_3(self):
        comp = {"infantaria": 7, "artilharia": 2, "tanque_medio": 2}
        s1 = stats_divisao(comp, nivel=1)
        s2 = stats_divisao(comp, nivel=2)
        s3 = stats_divisao(comp, nivel=3)

        self.assertGreater(s2["soft_attack"], s1["soft_attack"])
        self.assertGreater(s3["soft_attack"], s2["soft_attack"])
        self.assertGreater(s3["armor"], s1["armor"])

        # Aliado Nível III contra Inimigo Nível I deve vencer muito mais facilmente do que Nível I contra Nível III
        r_vantagem = simular_divisao(comp, terreno="floresta", atk_nivel=3, def_nivel=1)
        r_desvantagem = simular_divisao(comp, terreno="floresta", atk_nivel=1, def_nivel=3)
        self.assertGreater(r_vantagem["resultado"]["chance_vitoria"], r_desvantagem["resultado"]["chance_vitoria"])

    def test_cas_inimigo_recomenda_antiaerea_suporte(self):
        # Em cenário disputado com CAS inimigo ativo, o próprio modelo XGBoost escolhe Antiaérea sem regra forçada
        res = otimizar_divisao(
            terreno="floresta", def_cas_support=1, inimigo="infantaria_entrincheirada", largura_combate=30
        )
        self.assertEqual(res["recomendada"]["composicao_detalhada"].get("antiaerea_suporte"), 1)

    def test_orcamento_apertado_com_largura_alta_e_nivel_3(self):
        # Largura 40 + Nível III com teto de 1000 IC: deve reduzir largura automaticamente para respeitar o orçamento
        res = otimizar_divisao(
            terreno="planicie", largura_combate=40, atk_nivel=3, orcamento_ic=1000, inimigo="infantaria_artilharia"
        )
        self.assertLessEqual(res["recomendada"]["status"]["custo_ic"], 1000)
        self.assertLessEqual(res["custo_beneficio"]["status"]["custo_ic"], 1000)

    def test_antitanque_contra_blindada_e_penalidades_aprendidas_pela_ia(self):
        # Contra Divisão Blindada Pesada, adicionar Antitanque (furar blindagem) deve melhorar a chance prevista pela IA
        sem_at = simular_divisao({"infantaria": 8, "tanque_leve": 4, "engenharia": 1}, terreno="planicie", inimigo="blindada", cas_support=1, air_superiority=1.0)
        com_at = simular_divisao({"infantaria": 8, "tanque_leve": 4, "antitanque": 2, "engenharia": 1}, terreno="planicie", inimigo="blindada", cas_support=1, air_superiority=1.0)
        self.assertGreater(com_at["resultado"]["chance_vitoria"], sem_at["resultado"]["chance_vitoria"])

        # Em Montanha, a IA deve atribuir maior chance a Alpinistas do que à mesma divisão de Infantaria comum
        inf_mont = simular_divisao({"infantaria": 11, "artilharia": 2, "engenharia": 1}, terreno="montanha", inimigo="infantaria_entrincheirada")
        alp_mont = simular_divisao({"alpinistas": 11, "artilharia": 2, "engenharia": 1}, terreno="montanha", inimigo="infantaria_entrincheirada")
        self.assertGreater(alp_mont["resultado"]["chance_vitoria"], inf_mont["resultado"]["chance_vitoria"])

        # Em Pântano e Rio Grande, a IA deve atribuir maior chance a Fuzileiros do que a Infantaria comum
        inf_pant = simular_divisao({"infantaria": 12, "artilharia": 2, "engenharia": 1}, terreno="pantano", inimigo="infantaria_entrincheirada")
        fuz_pant = simular_divisao({"fuzileiros": 12, "artilharia": 2, "engenharia": 1}, terreno="pantano", inimigo="infantaria_entrincheirada")
        self.assertGreater(fuz_pant["resultado"]["chance_vitoria"], inf_pant["resultado"]["chance_vitoria"])

    def test_inimigo_personalizado_e_presets_ia(self):
        # Preset fraco da IA (6 Inf) deve ser muito mais fácil de vencer do que 9 Inf + Eng entrincheirada
        comp_9_1 = {"infantaria": 9, "artilharia": 1, "engenharia": 1, "artilharia_suporte": 1}
        vs_ia = simular_divisao(comp_9_1, terreno="floresta", inimigo="infantaria_basica_ia")
        vs_entr = simular_divisao(comp_9_1, terreno="floresta", inimigo="infantaria_entrincheirada")
        self.assertGreater(vs_ia["resultado"]["chance_vitoria"], vs_entr["resultado"]["chance_vitoria"])

        # Inimigo personalizado no otimizador e no simulador
        res_otim = otimizar_divisao(
            terreno="floresta",
            largura_combate=24,
            inimigo="personalizado",
            composicao_inimiga={"infantaria": 6},
            def_entrenchment=5,
        )
        self.assertIn("Personalizado", res_otim["parametros"]["inimigo_nome"])
        self.assertGreater(res_otim["recomendada"]["chance_vitoria"], 50.0)

        # Inimigo personalizado sem batalhões deve ser rejeitado
        with self.assertRaises(ValueError):
            simular_divisao(comp_9_1, terreno="floresta", inimigo="personalizado", composicao_inimiga={})

        # Via API HTTP (/api/simular com inimigo personalizado)
        client = TestClient(app)
        r_custom = client.post(
            "/api/simular",
            json={
                "composicao": comp_9_1,
                "terreno": "floresta",
                "inimigo": "personalizado",
                "composicao_inimiga": {"infantaria": 6},
                "def_entrenchment": 5,
            },
        )
        self.assertEqual(r_custom.status_code, 200)
        self.assertIn("Personalizado", r_custom.json()["parametros"]["inimigo_nome"])

    def test_api_endpoints(self):
        client = TestClient(app)

        r_saude = client.get("/api/saude")
        self.assertEqual(r_saude.status_code, 200)
        self.assertEqual(r_saude.json()["status"], "ok")

        r_opcoes = client.get("/api/opcoes")
        self.assertEqual(r_opcoes.status_code, 200)
        self.assertIn("montanha", r_opcoes.json()["terrenos"])

        r_otim = client.post(
            "/api/otimizar",
            json={
                "terreno": "pantano",
                "fort_level": 0,
                "combat_width": 24,
                "cas_support": 0,
                "inimigo": "infantaria_entrincheirada",
            },
        )
        self.assertEqual(r_otim.status_code, 200)
        body = r_otim.json()
        self.assertIn("recomendada", body)
        self.assertIn("custo_beneficio", body)

        # Largura acima de 40 deve ser rejeitada com 422
        r_inv = client.post("/api/otimizar", json={"terreno": "planicie", "combat_width": 80})
        self.assertEqual(r_inv.status_code, 422)

        # Deserto tem limite natural de forte 4; nível 5 sem flag avançada retorna 400, com flag retorna 200
        r_forte_blo = client.post("/api/otimizar", json={"terreno": "deserto", "fort_level": 5})
        self.assertEqual(r_forte_blo.status_code, 400)
        r_forte_ok = client.post("/api/otimizar", json={"terreno": "deserto", "fort_level": 5, "permitir_fortes_avancados": True})
        self.assertEqual(r_forte_ok.status_code, 200)

        # Front-end servido na raiz
        r_web = client.get("/")
        self.assertEqual(r_web.status_code, 200)
        self.assertIn("HOI4 Division Optimizer", r_web.text)


if __name__ == "__main__":
    unittest.main()
