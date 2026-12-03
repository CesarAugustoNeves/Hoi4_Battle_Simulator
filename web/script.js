// Estado da última resposta da API para alternar entre Mais Eficaz e Custo-Benefício
let ultimaResposta = null;
let modoAtual = 'recomendada';

// URL base da API: funciona tanto servido pelo FastAPI quanto aberto direto via file://
const API_BASE = window.location.protocol === 'file:' ? 'http://127.0.0.1:8000' : '';

// Metadados dos terrenos e batalhões carregados de /api/opcoes (com fallback local)
let dadosOpcoes = null;

const DICAS_TERRENO = {
    planicie: 'Terreno aberto ideal para divisões blindadas (Tanque Médio / Pesado).',
    deserto: 'Sem penalidade de ataque, mas com 15% de atrito e desgaste de suprimento.',
    floresta: 'Artilharia e blindados sofrem penalidades; boa cobertura para infantaria.',
    colina: 'Alpinistas (+20%) reduzem a penalidade base de -25% para apenas -5%.',
    urbano: 'Maior largura de combate (80). Tanques sofrem -40% a -50%; artilharia não perde ataque.',
    selva: 'Blindados sofrem penalidades severas (-30% a -60%) e 20% de atrito.',
    pantano: 'Fuzileiros (+30%) reduzem a penalidade de -40% para apenas -10%. Atrito alto (35%).',
    montanha: 'Terreno mais difícil (-50%). Alpinistas (+35%) são essenciais para atacar.',
};

async function carregarOpcoesTooltip() {
    try {
        const resp = await fetch(`${API_BASE}/api/opcoes`);
        if (resp.ok) {
            dadosOpcoes = await resp.json();
        }
    } catch {
        // Se a API estiver offline, o tooltip ainda mostra as informações básicas
    }
}

function formatarPercentual(valor) {
    const pct = Math.round(valor * 100);
    if (pct > 0) return { texto: `+${pct}%`, classe: 'val-pos' };
    if (pct < 0) return { texto: `${pct}%`, classe: 'val-neg' };
    return { texto: '0%', classe: 'val-neu' };
}

function montarHtmlTooltipTerreno(chave) {
    const info = dadosOpcoes?.terrenos_info?.[chave];
    const batalhoes = dadosOpcoes?.batalhoes || {};

    if (!info) {
        return `<div class="tooltip-header"><span class="tooltip-title">${chave}</span></div>
                <div class="tooltip-note">${DICAS_TERRENO[chave] || ''}</div>`;
    }

    const atkBase = formatarPercentual(info.penalidade_ataque);
    const atritoPct = Math.round(info.atrito * 100);
    const atritoClasse = atritoPct > 0 ? 'val-neg' : 'val-neu';

    // Lista modificadores reais de cada batalhão de combate neste terreno
    const linhasUnidades = [];
    Object.values(batalhoes)
        .filter(b => b.tipo === 'combate')
        .forEach(b => {
            const mod = b.ataque_terreno?.[chave] ?? 0;
            if (mod !== 0) {
                const f = formatarPercentual(mod);
                linhasUnidades.push(
                    `<div class="tooltip-row"><span>${b.nome}</span><span class="${f.classe}">${f.texto}</span></div>`
                );
            }
        });

    const blocoUnidades = linhasUnidades.length > 0
        ? `<div class="tooltip-section-title">Modificadores por Unidade</div>
           <div class="tooltip-units">${linhasUnidades.join('')}</div>`
        : `<div class="tooltip-section-title">Modificadores por Unidade</div>
           <div class="tooltip-row"><span>Todas as unidades</span><span class="val-neu">Sem penalidade</span></div>`;

    return `
        <div class="tooltip-header">
            <span class="tooltip-title">${info.nome}</span>
            <span class="tooltip-width">Width: ${info.largura_terreno}</span>
        </div>
        <div class="tooltip-metrics">
            <div class="tooltip-row">
                <span>Ataque Base do Terreno</span>
                <span class="${atkBase.classe}">${atkBase.texto}</span>
            </div>
            <div class="tooltip-row">
                <span>Largura de Combate</span>
                <span class="val-neu">${info.largura_terreno}</span>
            </div>
            <div class="tooltip-row">
                <span>Atrito</span>
                <span class="${atritoClasse}">${atritoPct}%</span>
            </div>
            <div class="tooltip-row">
                <span>Máx. Fortificação Base</span>
                <span class="val-neu">Nível ${info.max_forte}</span>
            </div>
        </div>
        ${blocoUnidades}
        <div class="tooltip-note">${DICAS_TERRENO[chave] || ''}</div>
    `;
}

function posicionarTooltip(card, tooltip) {
    const rect = card.getBoundingClientRect();
    const margem = 10;
    const tipRect = tooltip.getBoundingClientRect();

    // Tenta mostrar à direita do card; se não couber, mostra abaixo/acima
    let left = rect.right + margem;
    let top = rect.top;

    if (left + tipRect.width > window.innerWidth - margem) {
        left = Math.max(margem, rect.left + (rect.width - tipRect.width) / 2);
        top = rect.bottom + margem;
    }
    if (top + tipRect.height > window.innerHeight - margem) {
        top = Math.max(margem, window.innerHeight - tipRect.height - margem);
    }

    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
}

function inicializarTooltipsTerreno() {
    const tooltip = document.getElementById('terrain-tooltip');
    if (!tooltip) return;

    document.querySelectorAll('.terrain-card[data-terreno]').forEach(card => {
        const mostrar = () => {
            const chave = card.dataset.terreno;
            tooltip.innerHTML = montarHtmlTooltipTerreno(chave);
            tooltip.classList.remove('hidden');
            posicionarTooltip(card, tooltip);
        };
        const esconder = () => tooltip.classList.add('hidden');

        card.addEventListener('mouseenter', mostrar);
        card.addEventListener('focus', mostrar);
        card.addEventListener('mouseleave', esconder);
        card.addEventListener('blur', esconder);
    });

    window.addEventListener('scroll', () => tooltip.classList.add('hidden'), { passive: true });
}

carregarOpcoesTooltip();
inicializarTooltipsTerreno();

// Limite natural de fortificações por terreno (common/terrain/00_terrain.txt)
const LIMITE_FORTE_BASE = {
    planicie: { nome: 'Planície', max: 5 },
    deserto:  { nome: 'Deserto',  max: 4 },
    floresta: { nome: 'Floresta', max: 4 },
    colina:   { nome: 'Colina',   max: 5 },
    urbano:   { nome: 'Urbano',   max: 5 },
    selva:    { nome: 'Selva',    max: 3 },
    pantano:  { nome: 'Pântano',  max: 3 },
    montanha: { nome: 'Montanha', max: 4 },
};

function atualizarLimiteForte() {
    const terreno = document.getElementById('terreno').value;
    const avancados = document.getElementById('permitir_fortes_avancados').checked;
    const fortInput = document.getElementById('fort_level');
    const fortHelp = document.getElementById('fort-help');

    const infoApi = dadosOpcoes?.terrenos_info?.[terreno];
    const nomeTerreno = infoApi?.nome || LIMITE_FORTE_BASE[terreno]?.nome || terreno;
    const maxBase = infoApi?.max_forte ?? LIMITE_FORTE_BASE[terreno]?.max ?? 5;
    const limite = avancados ? 10 : maxBase;

    fortInput.max = limite;
    if (parseInt(fortInput.value, 10) > limite) {
        fortInput.value = limite;
    }

    fortHelp.textContent = avancados
        ? `Fortificações avançadas ativadas em ${nomeTerreno}: até nível 10 (base sem upgrades: ${maxBase})`
        : `Limite natural em ${nomeTerreno}: até nível ${maxBase} (sem upgrades de tecnologia)`;
}

// Seleção interativa dos cards de terreno
function selecionarTerreno(element, nomeTerreno) {
    document.querySelectorAll('.terrain-card').forEach(card => card.classList.remove('active'));
    element.classList.add('active');
    document.getElementById('terreno').value = nomeTerreno;
    atualizarLimiteForte();
}

// Controles de Suprimento (Atacante e Defensor)
function atualizarSuprimento(lado, valorStr) {
    const pct = parseInt(valorStr, 10);
    const label = document.getElementById(`${lado}-supply-label`);
    const card = document.getElementById(`${lado}_supply`).closest('.supply-card');

    let statusTexto = 'Total';
    let classe = 'supply-high';
    if (pct <= 35) {
        statusTexto = 'Crítico / Cercado';
        classe = 'supply-crit';
    } else if (pct <= 60) {
        statusTexto = 'Baixo';
        classe = 'supply-low';
    } else if (pct < 95) {
        statusTexto = 'Parcial';
        classe = 'supply-med';
    }

    label.textContent = `${pct}% • ${statusTexto}`;
    label.className = `supply-badge ${classe}`;

    card.querySelectorAll('.preset-btn').forEach(btn => {
        btn.classList.toggle('active', parseInt(btn.textContent, 10) === pct);
    });
}

function definirSuprimento(lado, pct) {
    const slider = document.getElementById(`${lado}_supply`);
    slider.value = pct;
    atualizarSuprimento(lado, pct);
}

// Alterna entre a opção "Mais Eficaz" e "Melhor Custo-Benefício (IC)"
function trocarModoResultado(modo) {
    if (!ultimaResposta || !ultimaResposta[modo]) return;
    modoAtual = modo;

    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.modo === modo);
    });

    renderizarOpcao(ultimaResposta[modo], ultimaResposta.parametros);
}

// Renderiza a divisão na grade no estilo HOI4
function renderizarDesignerHOI4(composicao) {
    const supportContainer = document.getElementById('support-slots');
    const combatContainer = document.getElementById('combat-slots');

    supportContainer.innerHTML = '';
    combatContainer.innerHTML = '';

    const suporte = [];
    const combate = [];

    const obterIcone = (nome) => {
        const lower = nome.toLowerCase();
        if (lower.includes('engenharia')) return '🛠️';
        if (lower.includes('antiaérea') || lower.includes('aa')) return '🎯';
        if (lower.includes('antitanque')) return '🏹';
        if (lower.includes('artilharia')) return '💥';
        if (lower.includes('alpinista')) return '⛰️';
        if (lower.includes('fuzileiro')) return '⚓';
        if (lower.includes('infantaria')) return '🪖';
        if (lower.includes('tanque pesado')) return '🛡️';
        if (lower.includes('tanque') || lower.includes('blindado')) return '🚜';
        if (lower.includes('recon')) return '🔭';
        return '🎖️';
    };

    // Separa entre suporte (companhias) e combate (batalhões)
    composicao.forEach(item => {
        if (item.toLowerCase().includes('companhia')) {
            suporte.push(item.replace(/^\d+x\s*/, ''));
        } else {
            const match = item.match(/^(\d+)x\s*(.*)$/);
            if (match) {
                const qtd = parseInt(match[1], 10);
                const nome = match[2];
                for (let i = 0; i < qtd; i++) {
                    combate.push(nome);
                }
            } else {
                combate.push(item);
            }
        }
    });

    // Renderiza Coluna de Suporte (Até 5 slots)
    for (let i = 0; i < 5; i++) {
        const slot = document.createElement('div');
        if (suporte[i]) {
            slot.className = 'designer-slot active';
            const textoCurto = suporte[i].replace(/^Companhia\s+(de\s+)?/i, '');
            slot.innerHTML = `<span class="slot-icon">${obterIcone(suporte[i])}</span><span class="slot-text">${textoCurto}</span>`;
        } else {
            slot.className = 'designer-slot empty';
            slot.innerHTML = '+';
        }
        supportContainer.appendChild(slot);
    }

    // Renderiza Grade de Combate (25 slots: 5 colunas x 5 linhas)
    for (let i = 0; i < 25; i++) {
        const slot = document.createElement('div');
        if (combate[i]) {
            slot.className = 'designer-slot active';
            const textoCurto = combate[i].replace(/^Batalh(ões|ão)\s+de\s+/i, '');
            slot.innerHTML = `<span class="slot-icon">${obterIcone(combate[i])}</span><span class="slot-text">${textoCurto}</span>`;
        } else {
            slot.className = 'designer-slot empty';
            slot.innerHTML = '+';
        }
        combatContainer.appendChild(slot);
    }
}

function renderizarOpcao(opcao, parametros) {
    renderizarDesignerHOI4(opcao.composicao);

    const status = opcao.status;
    document.getElementById('stat-vitoria').textContent = `${opcao.chance_vitoria.toFixed(1)}%`;
    document.getElementById('stat-ic').textContent = `${Math.round(status.custo_ic)} IC`;
    document.getElementById('stat-width').textContent = `${status.largura} / ${parametros.largura_combate}`;

    document.getElementById('stat-org').textContent = status.organizacao.toFixed(1);
    document.getElementById('stat-soft').textContent = status.soft_attack.toFixed(1);
    document.getElementById('stat-hard').textContent = status.hard_attack.toFixed(1);
    document.getElementById('stat-break').textContent = status.breakthrough.toFixed(1);
    document.getElementById('stat-def').textContent = status.defense.toFixed(1);
    document.getElementById('stat-armor-piercing').textContent = `${status.armor.toFixed(1)} / ${status.piercing.toFixed(1)}`;

    const lista = document.getElementById('explicacoes-lista');
    lista.innerHTML = '';
    (opcao.explicacoes || []).forEach(texto => {
        const li = document.createElement('li');
        li.textContent = texto;
        lista.appendChild(li);
    });

    document.getElementById('meta-info').textContent =
        `Inimigo: ${parametros.inimigo_nome} • ${parametros.candidatas_avaliadas} composições avaliadas pelo modelo XGBoost.`;
}

document.getElementById('optimizer-form').addEventListener('submit', async function (e) {
    e.preventDefault();

    const payload = {
        terreno: document.getElementById('terreno').value,
        rio: document.getElementById('rio').value,
        inimigo: document.getElementById('inimigo').value,
        fort_level: parseInt(document.getElementById('fort_level').value, 10),
        permitir_fortes_avancados: document.getElementById('permitir_fortes_avancados').checked,
        combat_width: parseInt(document.getElementById('combat_width').value, 10),
        cas_support: document.getElementById('cas_support').checked ? 1 : 0,
        def_cas_support: document.getElementById('def_cas_support').checked ? 1 : 0,
        atk_supply: parseInt(document.getElementById('atk_supply').value, 10) / 100,
        def_supply: parseInt(document.getElementById('def_supply').value, 10) / 100,
    };

    const btn = document.getElementById('btn-otimizar');
    const emptyState = document.getElementById('empty-state');
    const loading = document.getElementById('loading');
    const results = document.getElementById('results');
    const errorBox = document.getElementById('error-box');

    emptyState.classList.add('hidden');
    errorBox.classList.add('hidden');
    results.classList.add('hidden');
    loading.classList.remove('hidden');
    btn.disabled = true;

    try {
        const resposta = await fetch(`${API_BASE}/api/otimizar`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });

        if (!resposta.ok) {
            const detalhe = await resposta.json().catch(() => ({}));
            throw new Error(detalhe.detail || `Erro HTTP ${resposta.status}`);
        }

        ultimaResposta = await resposta.json();
        modoAtual = 'recomendada';
        document.querySelectorAll('.tab-btn').forEach(btnTab => {
            btnTab.classList.toggle('active', btnTab.dataset.modo === modoAtual);
        });

        renderizarOpcao(ultimaResposta.recomendada, ultimaResposta.parametros);
        results.classList.remove('hidden');
    } catch (erro) {
        errorBox.textContent = `Não foi possível consultar a API (${erro.message}). Verifique se o servidor FastAPI está rodando com: python -m uvicorn backend.api:app --reload`;
        errorBox.classList.remove('hidden');
    } finally {
        loading.classList.add('hidden');
        btn.disabled = false;
    }
});
