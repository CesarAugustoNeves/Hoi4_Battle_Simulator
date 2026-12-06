"""
API FastAPI do Otimizador de Divisões — HOI4.

Expõe o otimizador, o simulador manual (1x1) e a previsão direta do modelo XGBoost
via HTTP e serve o front-end em web/ na mesma porta.

Uso (na raiz do projeto):
    python -m uvicorn backend.api:app --reload
"""

from pathlib import Path
from typing import Dict, Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.batalhoes import (
    BATALHOES,
    LARGURA_MAXIMA,
    MAX_BATALHOES,
    MAX_SUPORTE,
    NIVEIS_EQUIPAMENTO,
    RIOS_INFO,
    TERRENOS,
    TERRENOS_INFO,
)
from backend.otimizador import INIMIGOS_PADRAO, otimizar_divisao, simular_divisao
from backend.prever import prever

PASTA_WEB = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(
    title="API — Otimizador de Divisões HOI4",
    description="API de otimização e simulação de divisões do Hearts of Iron IV usando XGBoost.",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def desabilitar_cache_frontend(request, call_next):
    response = await call_next(request)
    caminho = request.url.path
    if caminho == "/" or caminho.endswith((".html", ".js", ".css")):
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response

TerrenoLiteral = Literal[
    "planicie", "deserto", "floresta", "colina", "urbano", "selva", "pantano", "montanha"
]
RioLiteral = Literal["nenhum", "pequeno", "grande"]
InimigoLiteral = Literal[
    "infantaria_basica_ia",
    "infantaria_padrao_1936",
    "infantaria_entrincheirada",
    "infantaria_artilharia",
    "defesa_antitanque",
    "blindada",
    "misto",
    "personalizado",
]


class OtimizacaoRequest(BaseModel):
    terreno: TerrenoLiteral = "planicie"
    rio: RioLiteral = "nenhum"
    fort_level: int = Field(default=0, ge=0, le=10)
    permitir_fortes_avancados: bool = False
    direcoes_ataque: int = Field(default=1, ge=1, le=4)
    combat_width: int = Field(default=30, ge=6, le=LARGURA_MAXIMA)
    air_superiority: float = Field(default=0.0, ge=-1.0, le=1.0)
    cas_support: int = Field(default=0, ge=0, le=1)
    def_cas_support: int = Field(default=0, ge=0, le=1)
    atk_supply: float = Field(default=1.0, ge=0.3, le=1.0)
    def_supply: float = Field(default=1.0, ge=0.3, le=1.0)
    atk_planning: float = Field(default=0.0, ge=0.0, le=0.30)
    def_entrenchment: Optional[int] = Field(default=None, ge=0, le=25)
    orcamento_ic: Optional[int] = Field(default=None, ge=200, le=20000)
    atk_nivel: Literal[1, 2, 3] = 1
    def_nivel: Literal[1, 2, 3] = 1
    inimigo: InimigoLiteral = "infantaria_artilharia"
    composicao_inimiga: Optional[Dict[str, int]] = None


class SimulacaoManualRequest(BaseModel):
    composicao: Dict[str, int]
    terreno: TerrenoLiteral = "planicie"
    rio: RioLiteral = "nenhum"
    fort_level: int = Field(default=0, ge=0, le=10)
    permitir_fortes_avancados: bool = False
    direcoes_ataque: int = Field(default=1, ge=1, le=4)
    air_superiority: float = Field(default=0.0, ge=-1.0, le=1.0)
    cas_support: int = Field(default=0, ge=0, le=1)
    def_cas_support: int = Field(default=0, ge=0, le=1)
    atk_supply: float = Field(default=1.0, ge=0.3, le=1.0)
    def_supply: float = Field(default=1.0, ge=0.3, le=1.0)
    atk_planning: float = Field(default=0.0, ge=0.0, le=0.30)
    def_entrenchment: Optional[int] = Field(default=None, ge=0, le=25)
    atk_nivel: Literal[1, 2, 3] = 1
    def_nivel: Literal[1, 2, 3] = 1
    inimigo: InimigoLiteral = "infantaria_artilharia"
    composicao_inimiga: Optional[Dict[str, int]] = None


class CenarioRequest(BaseModel):
    atk_soft_attack: float
    atk_hard_attack: float
    atk_breakthrough: float
    atk_org: float
    atk_armor: float
    atk_piercing: float = 0.0
    atk_hardness: float
    atk_air_attack: float = 0.0
    atk_supply: float = Field(ge=0.0, le=1.0)
    atk_planning: float = Field(default=0.0, ge=0.0, le=0.30)
    def_defense: float
    def_soft_attack: float
    def_hard_attack: float
    def_org: float
    def_armor: float = 0.0
    def_hardness: float = Field(default=0.0, ge=0.0, le=1.0)
    def_piercing: float
    def_entrenchment: int = Field(ge=0, le=50)
    def_supply: float = Field(ge=0.0, le=1.0)
    terrain_mod: float
    fort_level: int = Field(ge=0, le=10)
    air_superiority: float = Field(default=0.0, ge=-1.0, le=1.0)
    cas_support: int = Field(ge=0, le=1)
    def_cas_support: int = Field(default=0, ge=0, le=1)


@app.get("/api/saude")
def saude():
    return {"status": "ok"}


@app.get("/api/opcoes")
def opcoes():
    inimigos = {
        chave: {
            "nome": dados["nome"],
            "descricao": dados["descricao"],
            "entrenchment": dados["entrenchment"],
        }
        for chave, dados in INIMIGOS_PADRAO.items()
    }
    inimigos["misto"] = {
        "nome": "Inimigo Misto (Geral)",
        "descricao": "Otimiza considerando a média contra todos os perfis defensivos.",
        "entrenchment": 10,
    }
    inimigos["personalizado"] = {
        "nome": "Personalizado (Montar Divisão Inimiga)",
        "descricao": "Monte uma estimativa da divisão defensora inimiga (batalhões e suportes).",
        "entrenchment": 5,
    }
    return {
        "limites": {
            "largura_minima": 6,
            "largura_maxima": LARGURA_MAXIMA,
            "max_batalhoes": MAX_BATALHOES,
            "max_suporte": MAX_SUPORTE,
            "max_planning": 0.30,
        },
        "terrenos": TERRENOS,
        "terrenos_info": TERRENOS_INFO,
        "rios": RIOS_INFO,
        "niveis_equipamento": NIVEIS_EQUIPAMENTO,
        "inimigos": inimigos,
        "batalhoes": BATALHOES,
    }


@app.post("/api/otimizar")
def api_otimizar(req: OtimizacaoRequest):
    try:
        return otimizar_divisao(
            terreno=req.terreno,
            rio=req.rio,
            fort_level=req.fort_level,
            permitir_fortes_avancados=req.permitir_fortes_avancados,
            direcoes_ataque=req.direcoes_ataque,
            largura_combate=req.combat_width,
            air_superiority=req.air_superiority,
            cas_support=req.cas_support,
            def_cas_support=req.def_cas_support,
            atk_supply=req.atk_supply,
            def_supply=req.def_supply,
            atk_planning=req.atk_planning,
            def_entrenchment=req.def_entrenchment,
            orcamento_ic=req.orcamento_ic,
            atk_nivel=req.atk_nivel,
            def_nivel=req.def_nivel,
            inimigo=req.inimigo,
            composicao_inimiga=req.composicao_inimiga,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@app.post("/api/simular")
def api_simular(req: SimulacaoManualRequest):
    try:
        return simular_divisao(
            composicao=req.composicao,
            terreno=req.terreno,
            rio=req.rio,
            fort_level=req.fort_level,
            permitir_fortes_avancados=req.permitir_fortes_avancados,
            direcoes_ataque=req.direcoes_ataque,
            air_superiority=req.air_superiority,
            cas_support=req.cas_support,
            def_cas_support=req.def_cas_support,
            atk_supply=req.atk_supply,
            def_supply=req.def_supply,
            atk_planning=req.atk_planning,
            def_entrenchment=req.def_entrenchment,
            atk_nivel=req.atk_nivel,
            def_nivel=req.def_nivel,
            inimigo=req.inimigo,
            composicao_inimiga=req.composicao_inimiga,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@app.post("/api/prever")
def api_prever(req: CenarioRequest):
    chance = prever(req.model_dump())
    classe = 1 if chance >= 0.5 else 0
    return {
        "classe_prevista": classe,
        "resultado": "Vitória" if classe == 1 else "Derrota",
        "chance_vitoria": round(chance * 100, 2),
        "probabilidade": chance,
    }


# Monta o front-end estático por último para não sobrescrever as rotas /api/*
if PASTA_WEB.exists():
    app.mount("/", StaticFiles(directory=str(PASTA_WEB), html=True), name="web")
