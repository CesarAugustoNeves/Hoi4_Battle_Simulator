"""
API FastAPI do HOI4 Division Optimizer.

Expõe o otimizador e a previsão do modelo XGBoost via HTTP e serve o front-end
em web/ na mesma porta para facilitar o uso local.

Uso (na raiz do projeto):
    uvicorn backend.api:app --reload
"""

from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.batalhoes import BATALHOES, LARGURA_MAXIMA, MAX_BATALHOES, MAX_SUPORTE, RIOS_INFO, TERRENOS, TERRENOS_INFO
from backend.otimizador import INIMIGOS_PADRAO, otimizar_divisao
from backend.prever import prever

PASTA_WEB = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(
    title="HOI4 Division Optimizer API",
    description="API de otimização de templates de divisão do Hearts of Iron IV usando XGBoost.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class OtimizacaoRequest(BaseModel):
    terreno: Literal[
        "planicie",
        "deserto",
        "floresta",
        "colina",
        "urbano",
        "selva",
        "pantano",
        "montanha",
    ] = "planicie"
    rio: Literal["nenhum", "pequeno", "grande"] = "nenhum"
    fort_level: int = Field(default=0, ge=0, le=10)
    permitir_fortes_avancados: bool = False
    combat_width: int = Field(default=30, ge=6, le=LARGURA_MAXIMA)
    cas_support: int = Field(default=0, ge=0, le=1)
    def_cas_support: int = Field(default=0, ge=0, le=1)
    atk_supply: float = Field(default=1.0, ge=0.3, le=1.0)
    def_supply: float = Field(default=1.0, ge=0.3, le=1.0)
    inimigo: Literal[
        "infantaria_entrincheirada",
        "infantaria_artilharia",
        "defesa_antitanque",
        "blindada",
        "misto",
    ] = "infantaria_artilharia"


class CenarioRequest(BaseModel):
    atk_soft_attack: float
    atk_hard_attack: float
    atk_breakthrough: float
    atk_org: float
    atk_armor: float
    atk_hardness: float
    atk_air_attack: float = 0.0
    atk_supply: float = Field(ge=0.0, le=1.0)
    def_defense: float
    def_soft_attack: float
    def_hard_attack: float
    def_org: float
    def_piercing: float
    def_entrenchment: int = Field(ge=0, le=50)
    def_supply: float = Field(ge=0.0, le=1.0)
    terrain_mod: float
    fort_level: int = Field(ge=0, le=10)
    cas_support: int = Field(ge=0, le=1)
    def_cas_support: int = Field(default=0, ge=0, le=1)


@app.get("/api/saude")
def saude():
    return {"status": "ok"}


@app.get("/api/opcoes")
def opcoes():
    inimigos = {
        chave: {"nome": dados["nome"], "descricao": dados["descricao"]}
        for chave, dados in INIMIGOS_PADRAO.items()
    }
    inimigos["misto"] = {
        "nome": "Inimigo Misto (Geral)",
        "descricao": "Otimiza considerando a média contra todos os perfis defensivos.",
    }
    return {
        "limites": {
            "largura_minima": 6,
            "largura_maxima": LARGURA_MAXIMA,
            "max_batalhoes": MAX_BATALHOES,
            "max_suporte": MAX_SUPORTE,
        },
        "terrenos": TERRENOS,
        "terrenos_info": TERRENOS_INFO,
        "rios": RIOS_INFO,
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
            largura_combate=req.combat_width,
            cas_support=req.cas_support,
            def_cas_support=req.def_cas_support,
            atk_supply=req.atk_supply,
            def_supply=req.def_supply,
            inimigo=req.inimigo,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@app.post("/api/prever")
def api_prever(req: CenarioRequest):
    chance = prever(req.model_dump())
    return {"chance_vitoria": round(chance * 100, 2), "probabilidade": chance}


# Monta o front-end estático por último para não sobrescrever as rotas /api/*
if PASTA_WEB.exists():
    app.mount("/", StaticFiles(directory=str(PASTA_WEB), html=True), name="web")
