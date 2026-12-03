// Estado da última resposta da API para alternar entre Mais Eficaz e Custo-Benefício
let ultimaResposta = null;
let modoAtual = 'recomendada';

// URL base da API: funciona tanto servido pelo FastAPI quanto aberto direto via file://
const API_BASE = window.location.protocol === 'file:' ? 'http://127.0.0.1:8000' : '';

// Seleção interativa dos cards de terreno
function selecionarTerreno(element, nomeTerreno) {
    document.querySelectorAll('.terrain-card').forEach(card => card.classList.remove('active'));
    element.classList.add('active');
    document.getElementById('terreno').value = nomeTerreno;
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
        inimigo: document.getElementById('inimigo').value,
        fort_level: parseInt(document.getElementById('fort_level').value, 10),
        combat_width: parseInt(document.getElementById('combat_width').value, 10),
        cas_support: document.getElementById('cas_support').checked ? 1 : 0,
        def_cas_support: document.getElementById('def_cas_support').checked ? 1 : 0,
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
