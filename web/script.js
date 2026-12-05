// Estado global da interface
let appModo = 'otimizador'; // 'otimizador' | 'simulador'
let ultimaResposta = null;
let modoAtual = 'recomendada';
let dadosOpcoes = null;

// URL base da API: funciona tanto servido pelo FastAPI quanto aberto direto via file://
const API_BASE = window.location.protocol === 'file:' ? 'http://127.0.0.1:8000' : '';

// Composição do modo Simulador Manual (começa zerada para o usuário montar do zero)
const composicaoManual = {
    infantaria: 0,
    motorizada: 0,
    alpinistas: 0,
    fuzileiros: 0,
    artilharia: 0,
    antitanque: 0,
    tanque_leve: 0,
    tanque_medio: 0,
    tanque_pesado: 0,
    engenharia: 0,
    artilharia_suporte: 0,
    antiaerea_suporte: 0,
    antitanque_suporte: 0,
    reconhecimento: 0,
};

// Composição da Divisão Inimiga Personalizada (começa com uma base leve comum da IA: 6 Infantaria)
const composicaoInimiga = {
    infantaria: 6,
    motorizada: 0,
    alpinistas: 0,
    fuzileiros: 0,
    artilharia: 0,
    antitanque: 0,
    tanque_leve: 0,
    tanque_medio: 0,
    tanque_pesado: 0,
    engenharia: 0,
    artilharia_suporte: 0,
    antiaerea_suporte: 0,
    antitanque_suporte: 0,
    reconhecimento: 0,
};

const UNIDADES_COMBATE_META = [
    { chave: 'infantaria', nome: 'Infantaria', largura: 2, icone: '🪖' },
    { chave: 'motorizada', nome: 'Motorizada', largura: 2, icone: '🚚' },
    { chave: 'alpinistas', nome: 'Alpinistas', largura: 2, icone: '⛰️' },
    { chave: 'fuzileiros', nome: 'Fuzileiros', largura: 2, icone: '⚓' },
    { chave: 'artilharia', nome: 'Artilharia', largura: 3, icone: '💥' },
    { chave: 'antitanque', nome: 'Antitanque', largura: 1, icone: '🏹' },
    { chave: 'tanque_leve', nome: 'Tanque Leve', largura: 2, icone: '🚜' },
    { chave: 'tanque_medio', nome: 'Tanque Médio', largura: 2, icone: '🚜' },
    { chave: 'tanque_pesado', nome: 'Tanque Pesado', largura: 2, icone: '🛡️' },
];

const UNIDADES_SUPORTE_META = [
    { chave: 'engenharia', nome: 'Engenharia' },
    { chave: 'artilharia_suporte', nome: 'Artilharia Sup.' },
    { chave: 'antiaerea_suporte', nome: 'Antiaérea Sup.' },
    { chave: 'antitanque_suporte', nome: 'Antitanque Sup.' },
    { chave: 'reconhecimento', nome: 'Reconhecimento' },
];

const DICAS_TERRENO = {
    planicie: 'Terreno aberto ideal para divisões blindadas (Tanque Médio / Motorizada).',
    deserto: 'Sem penalidade de ataque, mas com 15% de atrito e desgaste de suprimento.',
    floresta: 'Artilharia e blindados sofrem penalidades; boa cobertura para infantaria.',
    colina: 'Alpinistas (+20%) reduzem a penalidade base de -25% para apenas -5%.',
    urbano: 'Maior largura de combate (80). Tanques sofrem -40% a -50%; artilharia não perde ataque.',
    selva: 'Blindados sofrem penalidades severas (-30% a -60%) e 20% de atrito.',
    pantano: 'Fuzileiros (+30%) reduzem a penalidade de -40% para apenas -10%. Atrito alto (35%).',
    montanha: 'Terreno mais difícil (-50%). Alpinistas (+35%) são essenciais para atacar.',
};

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

const ENTRINCHEIRAMENTO_PADRAO = {
    infantaria_basica_ia: 5,
    infantaria_padrao_1936: 5,
    infantaria_artilharia: 12,
    infantaria_entrincheirada: 15,
    defesa_antitanque: 15,
    blindada: 8,
    misto: 10,
    personalizado: 5,
};

async function carregarOpcoesTooltip() {
    try {
        const resp = await fetch(`${API_BASE}/api/opcoes`);
        if (resp.ok) {
            dadosOpcoes = await resp.json();
        }
    } catch {
        // Fallback local já cobre tooltips básicos e limites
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
            tooltip.innerHTML = montarHtmlTooltipTerreno(card.dataset.terreno);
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

function zerarComposicaoManual() {
    Object.keys(composicaoManual).forEach(chave => {
        composicaoManual[chave] = 0;
    });
    UNIDADES_COMBATE_META.forEach(u => {
        const el = document.getElementById(`qty-${u.chave}`);
        if (el) el.textContent = '0';
    });
    UNIDADES_SUPORTE_META.forEach(s => {
        const cb = document.getElementById(`sup-${s.chave}`);
        if (cb) cb.checked = false;
    });
    atualizarContadorManual();
}

// Alternador Principal: Otimizador vs Simulador Manual (1x1)
function trocarModoApp(modo) {
    if (appModo === modo) return;
    appModo = modo;
    ultimaResposta = null;

    document.querySelectorAll('.mode-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.appMode === modo);
    });

    const isSim = modo === 'simulador';
    document.getElementById('manual-builder').classList.toggle('hidden', !isSim);
    document.getElementById('optimizer-only-controls').classList.toggle('hidden', isSim);
    document.getElementById('result-tabs').classList.toggle('hidden', isSim);

    // Limpa completamente o painel de resultados da aba anterior
    document.getElementById('results').classList.add('hidden');
    document.getElementById('error-box').classList.add('hidden');
    document.getElementById('loading').classList.add('hidden');

    const emptyState = document.getElementById('empty-state');
    emptyState.classList.remove('hidden');
    emptyState.innerHTML = isSim
        ? 'Monte sua divisão atacante à esquerda, configure o cenário e clique em <strong>Simular Batalha (IA)</strong> para avaliar no modelo XGBoost.'
        : 'Configure o terreno, o inimigo alvo e os parâmetros à esquerda e clique em <strong>Gerar Template Ideal</strong> para consultar o modelo XGBoost.';

    document.getElementById('btn-otimizar').textContent = isSim
        ? 'Simular Batalha (IA)'
        : 'Gerar Template Ideal';
    document.getElementById('result-panel-title').textContent = isSim
        ? 'Resultado da Simulação (1×1)'
        : 'Composição Recomendada';

    if (isSim) {
        zerarComposicaoManual();
    }
}

// Construtor Manual de Divisão
function inicializarConstrutorManual() {
    const combatGrid = document.getElementById('manual-combat-inputs');
    const supportGrid = document.getElementById('manual-support-inputs');

    combatGrid.innerHTML = '';
    UNIDADES_COMBATE_META.forEach(u => {
        const div = document.createElement('div');
        div.className = 'unit-counter-item';
        div.innerHTML = `
            <span class="unit-counter-name" title="${u.nome} (largura ${u.largura})">${u.icone} ${u.nome}</span>
            <div class="unit-counter-controls">
                <button type="button" class="qty-btn" onclick="alterarUnidadeManual('${u.chave}', -1)">-</button>
                <span class="qty-val" id="qty-${u.chave}">${composicaoManual[u.chave]}</span>
                <button type="button" class="qty-btn" onclick="alterarUnidadeManual('${u.chave}', 1)">+</button>
            </div>
        `;
        combatGrid.appendChild(div);
    });

    supportGrid.innerHTML = '';
    UNIDADES_SUPORTE_META.forEach(s => {
        const label = document.createElement('label');
        label.className = 'support-check-item';
        const checked = composicaoManual[s.chave] ? 'checked' : '';
        label.innerHTML = `
            <input type="checkbox" id="sup-${s.chave}" ${checked} onchange="alterarSuporteManual('${s.chave}', this.checked)">
            <span>${s.nome}</span>
        `;
        supportGrid.appendChild(label);
    });

    atualizarContadorManual();
}

function calcularTotaisManuais() {
    let largura = 0;
    let batalhoes = 0;
    UNIDADES_COMBATE_META.forEach(u => {
        const q = composicaoManual[u.chave] || 0;
        batalhoes += q;
        largura += q * u.largura;
    });
    return { largura, batalhoes };
}

function alterarUnidadeManual(chave, delta) {
    const atual = composicaoManual[chave] || 0;
    const novo = atual + delta;
    if (novo < 0) return;

    const meta = UNIDADES_COMBATE_META.find(u => u.chave === chave);
    const { largura, batalhoes } = calcularTotaisManuais();
    if (delta > 0 && (largura + meta.largura > 40 || batalhoes + 1 > 25)) {
        return;
    }

    composicaoManual[chave] = novo;
    document.getElementById(`qty-${chave}`).textContent = novo;
    atualizarContadorManual();
    atualizarPreviewManual();
}

function alterarSuporteManual(chave, ativo) {
    composicaoManual[chave] = ativo ? 1 : 0;
    atualizarPreviewManual();
}

function atualizarContadorManual() {
    const { largura, batalhoes } = calcularTotaisManuais();
    document.getElementById('manual-counter').textContent = `Largura: ${largura}/40 • ${batalhoes}/25`;
}

function atualizarPreviewManual() {
    // Se já havia um resultado exibido, invalida para não mostrar stats antigos junto da divisão alterada
    const results = document.getElementById('results');
    if (!results.classList.contains('hidden')) {
        results.classList.add('hidden');
        const emptyState = document.getElementById('empty-state');
        emptyState.classList.remove('hidden');
        emptyState.innerHTML = appModo === 'simulador'
            ? 'Divisão alterada — clique em <strong>Simular Batalha (IA)</strong> para recalcular a chance de vitória e os stats.'
            : 'Divisão inimiga alterada — clique em <strong>Gerar Template Ideal</strong> para recalcular.';
    }
}

// Construtor de Divisão Inimiga Personalizada
function inicializarConstrutorInimigo() {
    const combatGrid = document.getElementById('enemy-combat-inputs');
    const supportGrid = document.getElementById('enemy-support-inputs');
    if (!combatGrid || !supportGrid) return;

    combatGrid.innerHTML = '';
    UNIDADES_COMBATE_META.forEach(u => {
        const div = document.createElement('div');
        div.className = 'unit-counter-item';
        div.innerHTML = `
            <span class="unit-counter-name" title="${u.nome} (largura ${u.largura})">${u.icone} ${u.nome}</span>
            <div class="unit-counter-controls">
                <button type="button" class="qty-btn" onclick="alterarUnidadeInimiga('${u.chave}', -1)">-</button>
                <span class="qty-val" id="enemy-qty-${u.chave}">${composicaoInimiga[u.chave]}</span>
                <button type="button" class="qty-btn" onclick="alterarUnidadeInimiga('${u.chave}', 1)">+</button>
            </div>
        `;
        combatGrid.appendChild(div);
    });

    supportGrid.innerHTML = '';
    UNIDADES_SUPORTE_META.forEach(s => {
        const label = document.createElement('label');
        label.className = 'support-check-item';
        const checked = composicaoInimiga[s.chave] ? 'checked' : '';
        label.innerHTML = `
            <input type="checkbox" id="enemy-sup-${s.chave}" ${checked} onchange="alterarSuporteInimigo('${s.chave}', this.checked)">
            <span>${s.nome}</span>
        `;
        supportGrid.appendChild(label);
    });

    atualizarContadorInimigo();
}

function calcularTotaisInimigos() {
    let largura = 0;
    let batalhoes = 0;
    UNIDADES_COMBATE_META.forEach(u => {
        const q = composicaoInimiga[u.chave] || 0;
        batalhoes += q;
        largura += q * u.largura;
    });
    return { largura, batalhoes };
}

function alterarUnidadeInimiga(chave, delta) {
    const atual = composicaoInimiga[chave] || 0;
    const novo = atual + delta;
    if (novo < 0) return;

    const meta = UNIDADES_COMBATE_META.find(u => u.chave === chave);
    const { largura, batalhoes } = calcularTotaisInimigos();
    if (delta > 0 && (largura + meta.largura > 40 || batalhoes + 1 > 25)) {
        return;
    }

    composicaoInimiga[chave] = novo;
    const el = document.getElementById(`enemy-qty-${chave}`);
    if (el) el.textContent = novo;
    atualizarContadorInimigo();
    atualizarPreviewManual();
}

function alterarSuporteInimigo(chave, ativo) {
    composicaoInimiga[chave] = ativo ? 1 : 0;
    atualizarPreviewManual();
}

function atualizarContadorInimigo() {
    const el = document.getElementById('enemy-counter');
    if (!el) return;
    const { largura, batalhoes } = calcularTotaisInimigos();
    el.textContent = `Largura: ${largura}/40 • ${batalhoes}/25`;
}

function aplicarBaseInimiga(template) {
    Object.keys(composicaoInimiga).forEach(chave => {
        composicaoInimiga[chave] = template[chave] || 0;
    });
    UNIDADES_COMBATE_META.forEach(u => {
        const el = document.getElementById(`enemy-qty-${u.chave}`);
        if (el) el.textContent = composicaoInimiga[u.chave];
    });
    UNIDADES_SUPORTE_META.forEach(s => {
        const cb = document.getElementById(`enemy-sup-${s.chave}`);
        if (cb) cb.checked = Boolean(composicaoInimiga[s.chave]);
    });
    atualizarContadorInimigo();
    atualizarPreviewManual();
}

function atualizarModoInimigo() {
    const inimigo = document.getElementById('inimigo').value;
    const builder = document.getElementById('enemy-builder');
    if (builder) {
        builder.classList.toggle('hidden', inimigo !== 'personalizado');
    }
    atualizarEntrincheiramentoPadrao();
}

// Controles de Terreno, Forte, Planejamento, Entrincheiramento e Suprimento
function atualizarLimiteForte() {
    const terreno = document.getElementById('terreno').value;
    const avancados = document.getElementById('permitir_fortes_avancados').checked;
    const fortInput = document.getElementById('fort_level');
    const fortHelp = document.getElementById('fort-help');
    const direcoes = parseInt(document.getElementById('direcoes_ataque').value, 10) || 1;

    const infoApi = dadosOpcoes?.terrenos_info?.[terreno];
    const nomeTerreno = infoApi?.nome || LIMITE_FORTE_BASE[terreno]?.nome || terreno;
    const maxBase = infoApi?.max_forte ?? LIMITE_FORTE_BASE[terreno]?.max ?? 5;
    const limite = avancados ? 10 : maxBase;

    fortInput.max = limite;
    let fortVal = parseInt(fortInput.value, 10) || 0;
    if (fortVal > limite) {
        fortVal = limite;
        fortInput.value = limite;
    }

    const fortEfetivo = fortVal > 0 ? Math.max(1, fortVal - (direcoes - 1)) : 0;
    const extraFlank = (fortVal > 0 && direcoes > 1) ? ` • Efetivo c/ ${direcoes} direções: ${fortEfetivo}` : '';

    fortHelp.textContent = avancados
        ? `Avançados em ${nomeTerreno}: até nível 10 (base: ${maxBase})${extraFlank}`
        : `Limite natural em ${nomeTerreno}: até nível ${maxBase}${extraFlank}`;
}

function selecionarTerreno(element, nomeTerreno) {
    document.querySelectorAll('.terrain-card').forEach(card => card.classList.remove('active'));
    element.classList.add('active');
    document.getElementById('terreno').value = nomeTerreno;
    atualizarLimiteForte();
}

function atualizarPlanejamento(valorStr) {
    const pct = parseInt(valorStr, 10);
    const label = document.getElementById('planning-label');
    const card = document.getElementById('atk_planning').closest('.supply-card');

    label.textContent = pct === 0 ? '+0% • Sem Plano' : `+${pct}% Ataque & Break.`;
    card.querySelectorAll('.preset-btn').forEach(btn => {
        const num = parseInt(btn.textContent.replace(/[^\d]/g, ''), 10);
        btn.classList.toggle('active', num === pct);
    });
}

function definirPlanejamento(pct) {
    document.getElementById('atk_planning').value = pct;
    atualizarPlanejamento(pct);
}

function atualizarEntrincheiramento(valorStr) {
    const val = parseInt(valorStr, 10);
    const label = document.getElementById('entrenchment-label');
    const card = document.getElementById('def_entrenchment').closest('.supply-card');

    label.textContent = `${val} (+${val * 2}% Defesa)`;
    card.querySelectorAll('.preset-btn').forEach(btn => {
        btn.classList.toggle('active', parseInt(btn.textContent, 10) === val);
    });
}

function definirEntrincheiramento(val) {
    document.getElementById('def_entrenchment').value = val;
    atualizarEntrincheiramento(val);
}

function atualizarEntrincheiramentoPadrao() {
    const inimigo = document.getElementById('inimigo').value;
    const padrao = ENTRINCHEIRAMENTO_PADRAO[inimigo] ?? 12;
    definirEntrincheiramento(padrao);
}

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

function atualizarSuperioridadeAerea(valorStr) {
    const pct = parseInt(valorStr, 10);
    const label = document.getElementById('air-sup-label');
    const slider = document.getElementById('air_superiority');
    if (!label || !slider) return;
    const card = slider.closest('.supply-card');

    if (pct > 0) {
        const pen = Math.round(35 * (pct / 100));
        label.textContent = `+${pct}% • Ar Verde (-${pen}% Def. Inimiga)`;
        label.className = 'supply-badge air-green';
    } else if (pct < 0) {
        const pen = Math.round(35 * (Math.abs(pct) / 100));
        label.textContent = `${pct}% • Ar Vermelho (-${pen}% Break.)`;
        label.className = 'supply-badge air-red';
    } else {
        label.textContent = '0% • Ar Amarelo (Disputado)';
        label.className = 'supply-badge air-contested';
    }

    card.querySelectorAll('.preset-btn').forEach(btn => {
        const num = parseInt(btn.textContent.replace('%', ''), 10);
        btn.classList.toggle('active', num === pct);
    });
}

function definirSuperioridadeAerea(pct) {
    const slider = document.getElementById('air_superiority');
    if (!slider) return;
    slider.value = pct;
    atualizarSuperioridadeAerea(pct);
}

// Alterna entre "Mais Eficaz" e "Melhor Custo-Benefício (IC)" no modo Otimizador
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
        if (lower.includes('recon')) return '🔭';
        if (lower.includes('artilharia')) return '💥';
        if (lower.includes('motorizada')) return '🚚';
        if (lower.includes('alpinista')) return '⛰️';
        if (lower.includes('fuzileiro')) return '⚓';
        if (lower.includes('infantaria')) return '🪖';
        if (lower.includes('tanque pesado')) return '🛡️';
        if (lower.includes('tanque') || lower.includes('blindado')) return '🚜';
        return '🎖️';
    };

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
    const vitoriaEl = document.getElementById('stat-vitoria');
    vitoriaEl.textContent = `${opcao.chance_vitoria.toFixed(1)}% (${opcao.resultado})`;
    vitoriaEl.style.color = opcao.classe_prevista === 1 ? '#4CAF50' : '#ff6b6b';

    document.getElementById('stat-ic').textContent = `${Math.round(status.custo_ic)} IC`;
    document.getElementById('stat-width').textContent = appModo === 'simulador'
        ? `${status.largura} / 40`
        : `${status.largura} / ${parametros.largura_combate}`;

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

    document.getElementById('meta-info').textContent = appModo === 'simulador'
        ? `Inimigo: ${parametros.inimigo_nome} • Simulação direta da sua divisão pelo modelo XGBoost.`
        : `Inimigo: ${parametros.inimigo_nome} • ${parametros.candidatas_avaliadas} composições avaliadas pelo modelo XGBoost.`;
}

function extrairMensagemErroApi(detalhe, status) {
    if (typeof detalhe?.detail === 'string') {
        return detalhe.detail;
    }
    if (Array.isArray(detalhe?.detail) && detalhe.detail.length > 0) {
        return detalhe.detail
            .map(item => {
                const campo = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : '';
                return campo ? `${campo}: ${item.msg}` : item.msg;
            })
            .join(' | ');
    }
    return `Erro HTTP ${status}`;
}

document.getElementById('optimizer-form').addEventListener('submit', async function (e) {
    e.preventDefault();

    const btn = document.getElementById('btn-otimizar');
    const emptyState = document.getElementById('empty-state');
    const loading = document.getElementById('loading');
    const results = document.getElementById('results');
    const errorBox = document.getElementById('error-box');

    const fortLevel = parseInt(document.getElementById('fort_level').value, 10);
    if (Number.isNaN(fortLevel)) {
        errorBox.textContent = 'Informe um número válido para o Nível de Fortificação.';
        errorBox.classList.remove('hidden');
        return;
    }

    if (appModo === 'simulador') {
        const { batalhoes } = calcularTotaisManuais();
        if (batalhoes === 0) {
            errorBox.textContent = 'Adicione pelo menos 1 batalhão de combate antes de simular a batalha.';
            errorBox.classList.remove('hidden');
            return;
        }
    } else {
        const cw = parseInt(document.getElementById('combat_width').value, 10);
        if (Number.isNaN(cw) || cw < 6 || cw > 40) {
            errorBox.textContent = 'Informe uma Largura de Combate válida entre 6 e 40.';
            errorBox.classList.remove('hidden');
            return;
        }
    }

    const inimigoSelecionado = document.getElementById('inimigo').value;
    if (inimigoSelecionado === 'personalizado') {
        const { batalhoes: batInimigo } = calcularTotaisInimigos();
        if (batInimigo === 0) {
            errorBox.textContent = 'Adicione pelo menos 1 batalhão de combate na Divisão Inimiga Personalizada.';
            errorBox.classList.remove('hidden');
            return;
        }
    }

    const basePayload = {
        terreno: document.getElementById('terreno').value,
        rio: document.getElementById('rio').value,
        inimigo: inimigoSelecionado,
        composicao_inimiga: inimigoSelecionado === 'personalizado' ? { ...composicaoInimiga } : null,
        fort_level: fortLevel,
        permitir_fortes_avancados: document.getElementById('permitir_fortes_avancados').checked,
        direcoes_ataque: parseInt(document.getElementById('direcoes_ataque').value, 10),
        air_superiority: parseInt(document.getElementById('air_superiority').value, 10) / 100,
        cas_support: document.getElementById('cas_support').checked ? 1 : 0,
        def_cas_support: document.getElementById('def_cas_support').checked ? 1 : 0,
        atk_supply: parseInt(document.getElementById('atk_supply').value, 10) / 100,
        def_supply: parseInt(document.getElementById('def_supply').value, 10) / 100,
        atk_planning: parseInt(document.getElementById('atk_planning').value, 10) / 100,
        def_entrenchment: parseInt(document.getElementById('def_entrenchment').value, 10),
        atk_nivel: parseInt(document.getElementById('atk_nivel').value, 10),
        def_nivel: parseInt(document.getElementById('def_nivel').value, 10),
    };

    emptyState.classList.add('hidden');
    errorBox.classList.add('hidden');
    results.classList.add('hidden');
    loading.classList.remove('hidden');
    btn.disabled = true;

    try {
        let endpoint = `${API_BASE}/api/otimizar`;
        let payload = basePayload;

        if (appModo === 'simulador') {
            endpoint = `${API_BASE}/api/simular`;
            payload = { ...basePayload, composicao: { ...composicaoManual } };
        } else {
            const orcamentoVal = document.getElementById('orcamento_ic').value;
            payload = {
                ...basePayload,
                combat_width: parseInt(document.getElementById('combat_width').value, 10),
                orcamento_ic: orcamentoVal ? parseInt(orcamentoVal, 10) : null,
            };
        }

        const resposta = await fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });

        if (!resposta.ok) {
            const detalhe = await resposta.json().catch(() => ({}));
            const erroApi = new Error(extrairMensagemErroApi(detalhe, resposta.status));
            erroApi.ehErroHttp = true;
            throw erroApi;
        }

        const dados = await resposta.json();
        ultimaResposta = dados;

        if (appModo === 'simulador') {
            renderizarOpcao(dados.resultado, dados.parametros);
        } else {
            modoAtual = 'recomendada';
            document.querySelectorAll('.tab-btn').forEach(btnTab => {
                btnTab.classList.toggle('active', btnTab.dataset.modo === modoAtual);
            });
            renderizarOpcao(dados.recomendada, dados.parametros);
        }

        results.classList.remove('hidden');
    } catch (erro) {
        errorBox.textContent = erro.ehErroHttp
            ? `Parâmetro inválido: ${erro.message}`
            : `Não foi possível conectar à API (${erro.message}). Verifique se o servidor FastAPI está rodando com: python -m uvicorn backend.api:app --reload`;
        errorBox.classList.remove('hidden');
    } finally {
        loading.classList.add('hidden');
        btn.disabled = false;
    }
});

// Inicialização
carregarOpcoesTooltip();
inicializarTooltipsTerreno();
inicializarConstrutorManual();
inicializarConstrutorInimigo();
document.getElementById('inimigo')?.addEventListener('change', atualizarModoInimigo);
atualizarModoInimigo();
atualizarSuperioridadeAerea(0);
atualizarLimiteForte();
