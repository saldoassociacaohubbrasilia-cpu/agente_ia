/*!
 * Saldo+ Chat — widget de suporte para a Ludos Pro.
 *
 * Como incluir (uma linha só, por exemplo numa tag "HTML personalizado" do
 * Google Tag Manager):
 *
 *   <script src="https://SUA-API/widget/saldo-chat.js" data-api="https://SUA-API/api/v1/widget"></script>
 *
 * Atributos opcionais na tag <script>:
 *   data-api    URL base da API (ou "demo" para testar sem backend)
 *   data-rotas  rotas (parte "#/..." da URL) onde a bolinha aparece, separadas
 *               por vírgula, ou "*" para todas
 *   data-abrir  "true" para já abrir a janela ao carregar (útil em testes)
 *   data-whatsapp  número do suporte (substitui WHATSAPP_NUMERO abaixo)
 *
 * Regras de segurança deste arquivo:
 *   - Nunca usa innerHTML: todo texto (da API ou do usuário) entra via textContent.
 *   - Não lê nada da página da Ludos (nem DOM, nem cookies, nem storage dela),
 *     só o endereço (location.hash) para saber se deve aparecer.
 *   - Fica dentro de um Shadow DOM fechado: o CSS da Ludos não quebra o widget
 *     e o CSS do widget não quebra a Ludos.
 */
(function () {
  'use strict';

  // ======================================================================
  // CONFIGURAÇÃO — edite aqui
  // ======================================================================

  // Número do WhatsApp do suporte: só dígitos, com 55 + DDD. Ex.: '5561999999999'.
  // Enquanto estiver vazio, o botão de WhatsApp não aparece.
  var WHATSAPP_NUMERO = '';

  // URL da API usada quando a tag <script> não tiver data-api.
  var API_PADRAO = '';

  // Rotas da Ludos onde a bolinha aparece (comparadas com o início do location.hash).
  // Use ['*'] para aparecer em todas as páginas.
  var ROTAS_PADRAO = ['#/courses/courses-new'];

  var CAMINHO_SESSAO = '/sessao';
  var CAMINHO_CHAT = '/chat';
  var TAMANHO_MAX_MENSAGEM = 1000;
  var TEMPO_LIMITE_MS = 30000;
  var MAX_HISTORICO = 50;
  var MAX_TAMANHO_RESPOSTA = 4000;

  var TEXTO_BOAS_VINDAS =
    'Olá! Sou o assistente virtual do Saldo+. Posso tirar dúvidas sobre a plataforma ' +
    'e os materiais do programa. Como posso ajudar?';
  var TEXTO_AVISO = 'Assistente com IA, pode errar. Não digite dados pessoais (nome completo, CPF, telefone, e-mail).';

  // ======================================================================

  if (window.__saldoChatCarregado) return; // evita carregar duas vezes
  window.__saldoChatCarregado = true;

  var CORES = {
    azul: '#002364',
    verde: '#11B2A8',
    laranja: '#F08105',
    rosa: '#E72486',
    preto: '#1C1C1C',
    cinza: '#F1F1F1'
  };

  var CHAVE = {
    historico: 'saldoChat:v1:historico',
    sessao: 'saldoChat:v1:sessao',
    token: 'saldoChat:v1:token',
    visto: 'saldoChat:v1:visto'
  };

  // ---------- leitura da configuração da tag ----------
  var scriptAtual = document.currentScript;
  function atributo(nome) {
    return scriptAtual && scriptAtual.getAttribute(nome);
  }

  var apiBase = (atributo('data-api') || API_PADRAO || '').trim().replace(/\/+$/, '');
  var modoDemo = apiBase === 'demo';
  var rotasAttr = atributo('data-rotas');
  var rotas = rotasAttr
    ? rotasAttr.split(',').map(function (r) { return r.trim(); }).filter(Boolean)
    : ROTAS_PADRAO;
  var abrirAoCarregar = atributo('data-abrir') === 'true';
  if (atributo('data-whatsapp')) WHATSAPP_NUMERO = atributo('data-whatsapp').replace(/\D/g, '');

  function apiValida(url) {
    if (modoDemo) return true;
    if (/^https:\/\//i.test(url)) return true;
    return /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(url); // http só em testes locais
  }

  if (!apiValida(apiBase)) {
    console.warn('[Saldo+ Chat] data-api ausente ou inválida (use https://...). Widget não carregado.');
    return;
  }
  if (!/^\d{12,13}$/.test(WHATSAPP_NUMERO)) {
    console.warn('[Saldo+ Chat] WHATSAPP_NUMERO não configurado: o botão de WhatsApp ficará oculto.');
  }

  // ---------- sessionStorage com try/catch (pode estar bloqueado) ----------
  function ler(chave) {
    try { return window.sessionStorage.getItem(chave); } catch (e) { return null; }
  }
  function gravar(chave, valor) {
    try { window.sessionStorage.setItem(chave, valor); } catch (e) { /* segue sem guardar */ }
  }
  function remover(chave) {
    try { window.sessionStorage.removeItem(chave); } catch (e) { /* nada */ }
  }

  function gerarId() {
    if (window.crypto && window.crypto.randomUUID) return window.crypto.randomUUID();
    var bytes = new Uint8Array(16);
    window.crypto.getRandomValues(bytes);
    return Array.prototype.map.call(bytes, function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
  }

  var sessionId = ler(CHAVE.sessao);
  if (!sessionId) {
    sessionId = gerarId();
    gravar(CHAVE.sessao, sessionId);
  }

  function carregarHistorico() {
    try {
      var dados = JSON.parse(ler(CHAVE.historico) || '[]');
      if (!Array.isArray(dados)) return [];
      return dados.filter(function (m) {
        return m && (m.autor === 'usuario' || m.autor === 'agente') && typeof m.texto === 'string';
      }).slice(-MAX_HISTORICO);
    } catch (e) {
      return [];
    }
  }
  function salvarHistorico() {
    gravar(CHAVE.historico, JSON.stringify(historico.slice(-MAX_HISTORICO)));
  }
  var historico = carregarHistorico();

  // ---------- helpers de DOM (sem innerHTML) ----------
  function el(tag, classe, texto) {
    var n = document.createElement(tag);
    if (classe) n.className = classe;
    if (texto != null) n.textContent = texto;
    return n;
  }

  var SVG_NS = 'http://www.w3.org/2000/svg';
  var ICONES = {
    chat: 'M4 4h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-5 4v-4H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z',
    fechar: 'M6 6l12 12M18 6L6 18',
    enviar: 'M4 12l16-8-6 16-2-6-8-2z',
    whatsapp: 'M12 3a9 9 0 0 0-7.8 13.5L3 21l4.6-1.2A9 9 0 1 0 12 3zm-3 5c.3 0 .6 0 .8.5l.9 2c.1.3 0 .6-.2.8l-.6.7c.6 1.2 1.6 2.2 2.9 2.9l.7-.6c.2-.2.5-.3.8-.2l2 .9c.4.2.5.5.5.8 0 1.3-1.1 2.2-2.4 2-3.6-.5-6.4-3.3-6.9-6.9C7 9.1 7.8 8 9 8z'
  };
  function icone(nome, preenchido) {
    var svg = document.createElementNS(SVG_NS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('width', '24');
    svg.setAttribute('height', '24');
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
    var path = document.createElementNS(SVG_NS, 'path');
    path.setAttribute('d', ICONES[nome]);
    if (preenchido) {
      path.setAttribute('fill', 'currentColor');
    } else {
      path.setAttribute('fill', 'none');
      path.setAttribute('stroke', 'currentColor');
      path.setAttribute('stroke-width', '2');
      path.setAttribute('stroke-linecap', 'round');
      path.setAttribute('stroke-linejoin', 'round');
    }
    svg.appendChild(path);
    return svg;
  }

  // Formatação mínima e segura das respostas: parágrafos, listas com "-" e **negrito**.
  function preencherTextoFormatado(container, texto) {
    var linhas = texto.split(/\r?\n/);
    var lista = null;
    linhas.forEach(function (linha) {
      var item = linha.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
      if (item) {
        if (!lista) {
          lista = el('ul');
          container.appendChild(lista);
        }
        var li = el('li');
        adicionarNegrito(li, item[1]);
        lista.appendChild(li);
        return;
      }
      lista = null;
      if (!linha.trim()) return;
      var p = el('p');
      adicionarNegrito(p, linha);
      container.appendChild(p);
    });
  }
  function adicionarNegrito(alvo, texto) {
    var partes = texto.split(/\*\*(.+?)\*\*/g);
    partes.forEach(function (parte, i) {
      if (!parte) return;
      alvo.appendChild(i % 2 === 1 ? el('strong', null, parte) : document.createTextNode(parte));
    });
  }

  // ---------- estilos (vivem só dentro do Shadow DOM) ----------
  var CSS = [
    ':host { all: initial; }',
    '.raiz, .raiz * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; letter-spacing: normal; text-transform: none; }',
    '.raiz { position: fixed; right: 20px; bottom: 20px; z-index: 2147483000; color: ' + CORES.preto + '; font-size: 15px; line-height: 1.45; }',
    'button { font: inherit; cursor: pointer; border: 0; margin: 0; }',
    'button:focus-visible, a:focus-visible { outline: 3px solid ' + CORES.verde + '; outline-offset: 2px; }',

    /* bolinha */
    '.bolinha { position: relative; width: 60px; height: 60px; border-radius: 50%; background: ' + CORES.azul + '; color: #fff; display: flex; align-items: center; justify-content: center; box-shadow: 0 6px 20px rgba(0,35,100,.35); transition: transform .15s ease; padding: 0; }',
    '.bolinha:hover { transform: scale(1.06); }',
    '.bolinha svg { width: 28px; height: 28px; }',
    '.selo { position: absolute; top: 2px; right: 2px; width: 14px; height: 14px; border-radius: 50%; background: ' + CORES.laranja + '; border: 2px solid #fff; }',
    '.selo[hidden] { display: none; }',

    /* janela */
    '.janela { position: absolute; right: 0; bottom: 76px; width: 370px; height: 560px; max-height: calc(100vh - 110px); background: #fff; border-radius: 16px; box-shadow: 0 12px 40px rgba(28,28,28,.25); display: flex; flex-direction: column; overflow: hidden; opacity: 0; transform: translateY(12px) scale(.98); transform-origin: bottom right; pointer-events: none; visibility: hidden; transition: opacity .18s ease, transform .18s ease, visibility 0s linear .18s; }',
    '.janela.aberta { opacity: 1; transform: none; pointer-events: auto; visibility: visible; transition: opacity .18s ease, transform .18s ease; }',

    '.topo { background: ' + CORES.azul + '; color: #fff; padding: 14px 14px 12px 16px; display: flex; align-items: center; gap: 12px; }',
    '.avatar { width: 38px; height: 38px; border-radius: 50%; background: #fff; color: ' + CORES.azul + '; display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 15px; flex: none; }',
    '.titulos { flex: 1; min-width: 0; }',
    '.titulo { font-weight: 700; font-size: 16px; margin: 0; }',
    '.subtitulo { font-size: 12.5px; opacity: .85; margin: 0; display: flex; align-items: center; gap: 6px; }',
    '.online { width: 8px; height: 8px; border-radius: 50%; background: ' + CORES.verde + '; display: inline-block; }',
    '.fechar { background: transparent; color: #fff; width: 36px; height: 36px; border-radius: 8px; display: flex; align-items: center; justify-content: center; padding: 0; }',
    '.fechar:hover { background: rgba(255,255,255,.12); }',
    '.faixa { display: flex; height: 4px; }',
    '.faixa span { flex: 1; }',

    '.mensagens { flex: 1; overflow-y: auto; padding: 16px 14px; background: #fff; display: flex; flex-direction: column; gap: 10px; overscroll-behavior: contain; }',
    '.msg { max-width: 85%; padding: 10px 13px; border-radius: 14px; word-wrap: break-word; overflow-wrap: anywhere; white-space: normal; }',
    '.msg p { margin: 0 0 6px; } .msg p:last-child { margin-bottom: 0; }',
    '.msg ul { margin: 4px 0 6px; padding-left: 18px; } .msg li { margin: 2px 0; }',
    '.msg strong { font-weight: 700; }',
    '.agente { align-self: flex-start; background: ' + CORES.cinza + '; color: ' + CORES.preto + '; border-bottom-left-radius: 4px; }',
    '.usuario { align-self: flex-end; background: ' + CORES.azul + '; color: #fff; border-bottom-right-radius: 4px; white-space: pre-wrap; }',
    '.erro { border-left: 3px solid ' + CORES.rosa + '; }',

    '.suporte { align-self: flex-start; max-width: 85%; background: #fff; border: 1px solid #dfe3ea; border-radius: 14px; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px; }',
    '.suporte p { margin: 0; font-size: 13.5px; }',
    '.botao-whats { display: inline-flex; align-items: center; justify-content: center; gap: 8px; background: ' + CORES.verde + '; color: ' + CORES.preto + '; font-weight: 700; text-decoration: none; padding: 10px 14px; border-radius: 10px; font-size: 14px; }',
    '.botao-whats:hover { filter: brightness(1.05); }',
    '.botao-whats svg { width: 20px; height: 20px; }',

    '.digitando { align-self: flex-start; background: ' + CORES.cinza + '; border-radius: 14px; border-bottom-left-radius: 4px; padding: 12px 14px; display: flex; gap: 5px; align-items: center; }',
    '.digitando span { width: 8px; height: 8px; border-radius: 50%; animation: pulo 1.2s infinite ease-in-out; }',
    '.digitando span:nth-child(1) { background: ' + CORES.verde + '; }',
    '.digitando span:nth-child(2) { background: ' + CORES.laranja + '; animation-delay: .15s; }',
    '.digitando span:nth-child(3) { background: ' + CORES.rosa + '; animation-delay: .3s; }',
    '@keyframes pulo { 0%, 80%, 100% { transform: translateY(0); opacity: .5; } 40% { transform: translateY(-5px); opacity: 1; } }',
    '.so-leitor { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }',

    '.rodape { border-top: 1px solid #e6e8ee; padding: 10px 12px 8px; background: #fff; }',
    '.entrada { display: flex; align-items: flex-end; gap: 8px; background: ' + CORES.cinza + '; border-radius: 12px; padding: 6px 6px 6px 12px; border: 2px solid transparent; }',
    '.entrada:focus-within { border-color: ' + CORES.verde + '; }',
    'textarea { flex: 1; border: 0; background: transparent; resize: none; font: inherit; color: ' + CORES.preto + '; font-size: 15px; line-height: 1.4; max-height: 110px; min-height: 22px; padding: 6px 0; margin: 0; outline: none; }',
    'textarea::placeholder { color: #6b7280; }',
    '.enviar { width: 38px; height: 38px; border-radius: 10px; background: ' + CORES.azul + '; color: #fff; display: flex; align-items: center; justify-content: center; flex: none; padding: 0; }',
    '.enviar:disabled { background: #b8bfcc; cursor: not-allowed; }',
    '.enviar svg { width: 20px; height: 20px; }',
    '.aviso { font-size: 11.5px; color: #5b6170; margin: 6px 2px 0; display: flex; justify-content: space-between; gap: 8px; }',
    '.contador { flex: none; } .contador.alerta { color: ' + CORES.rosa + '; font-weight: 700; }',

    /* celular: janela em tela cheia */
    '@media (max-width: 480px) {',
    '  .raiz { right: 16px; bottom: 16px; }',
    '  .janela { position: fixed; inset: 0; width: 100%; height: 100%; max-height: none; border-radius: 0; bottom: 0; right: 0; }',
    '  .janela.aberta ~ .bolinha { display: none; }',
    '  textarea { font-size: 16px; }', /* evita zoom automático no iPhone */
    '}',
    '@media (prefers-reduced-motion: reduce) { .janela, .bolinha { transition: none; } .digitando span { animation: none; opacity: .8; } }'
  ].join('\n');

  // ---------- montagem ----------
  var host = document.createElement('saldo-chat');
  var raizShadow = host.attachShadow({ mode: 'closed' });
  var estilo = document.createElement('style');
  estilo.textContent = CSS;
  raizShadow.appendChild(estilo);

  var raiz = el('div', 'raiz');
  raizShadow.appendChild(raiz);

  // janela
  var janela = el('section', 'janela');
  janela.id = 'saldo-chat-janela';
  janela.setAttribute('role', 'dialog');
  janela.setAttribute('aria-label', 'Assistente Saldo+');
  janela.setAttribute('aria-hidden', 'true');

  var topo = el('header', 'topo');
  var avatar = el('div', 'avatar', 'S+');
  avatar.setAttribute('aria-hidden', 'true');
  var titulos = el('div', 'titulos');
  titulos.appendChild(el('p', 'titulo', 'Assistente Saldo+'));
  var subtitulo = el('p', 'subtitulo');
  subtitulo.appendChild(el('span', 'online'));
  subtitulo.appendChild(document.createTextNode('Tira-dúvidas da plataforma'));
  titulos.appendChild(subtitulo);
  var botaoFechar = el('button', 'fechar');
  botaoFechar.type = 'button';
  botaoFechar.setAttribute('aria-label', 'Fechar chat');
  botaoFechar.appendChild(icone('fechar'));
  topo.appendChild(avatar);
  topo.appendChild(titulos);
  topo.appendChild(botaoFechar);

  var faixa = el('div', 'faixa');
  faixa.setAttribute('aria-hidden', 'true');
  [CORES.verde, CORES.laranja, CORES.rosa].forEach(function (cor) {
    var s = el('span');
    s.style.background = cor;
    faixa.appendChild(s);
  });

  var areaMensagens = el('div', 'mensagens');
  areaMensagens.setAttribute('role', 'log');
  areaMensagens.setAttribute('aria-live', 'polite');
  areaMensagens.setAttribute('aria-label', 'Mensagens');

  var rodape = el('div', 'rodape');
  var formulario = el('form');
  formulario.setAttribute('novalidate', '');
  var entrada = el('div', 'entrada');
  var campo = el('textarea');
  campo.rows = 1;
  campo.maxLength = TAMANHO_MAX_MENSAGEM;
  campo.placeholder = 'Digite sua dúvida...';
  campo.setAttribute('aria-label', 'Digite sua dúvida');
  var botaoEnviar = el('button', 'enviar');
  botaoEnviar.type = 'submit';
  botaoEnviar.setAttribute('aria-label', 'Enviar mensagem');
  botaoEnviar.appendChild(icone('enviar', true));
  botaoEnviar.disabled = true;
  entrada.appendChild(campo);
  entrada.appendChild(botaoEnviar);
  formulario.appendChild(entrada);
  var aviso = el('p', 'aviso');
  aviso.appendChild(el('span', null, TEXTO_AVISO));
  var contador = el('span', 'contador');
  aviso.appendChild(contador);
  rodape.appendChild(formulario);
  rodape.appendChild(aviso);

  janela.appendChild(topo);
  janela.appendChild(faixa);
  janela.appendChild(areaMensagens);
  janela.appendChild(rodape);

  // bolinha
  var bolinha = el('button', 'bolinha');
  bolinha.type = 'button';
  bolinha.setAttribute('aria-label', 'Abrir chat de ajuda do Saldo+');
  bolinha.setAttribute('aria-expanded', 'false');
  bolinha.setAttribute('aria-controls', 'saldo-chat-janela');
  bolinha.appendChild(icone('chat'));
  var selo = el('span', 'selo');
  selo.setAttribute('aria-hidden', 'true');
  selo.hidden = ler(CHAVE.visto) === '1';
  bolinha.appendChild(selo);

  raiz.appendChild(janela);
  raiz.appendChild(bolinha);

  // ---------- renderização das mensagens ----------
  function rolarParaFim() {
    areaMensagens.scrollTop = areaMensagens.scrollHeight;
  }

  function desenharMensagem(m) {
    var bolha = el('div', 'msg ' + (m.autor === 'usuario' ? 'usuario' : 'agente') + (m.erro ? ' erro' : ''));
    if (m.autor === 'usuario') {
      bolha.textContent = m.texto;
    } else {
      preencherTextoFormatado(bolha, m.texto);
    }
    areaMensagens.appendChild(bolha);
    if (m.autor === 'agente' && m.suporte) desenharCartaoSuporte(m.pergunta || '');
  }

  function linkWhatsApp(pergunta) {
    var resumo = (pergunta || '').replace(/\s+/g, ' ').trim().slice(0, 300);
    var texto = 'Olá! Vim pelo assistente do Saldo+ na Ludos Pro e preciso de ajuda' +
      (resumo ? ' com: "' + resumo + '"' : '.');
    return 'https://wa.me/' + WHATSAPP_NUMERO + '?text=' + encodeURIComponent(texto);
  }

  function desenharCartaoSuporte(pergunta) {
    if (!/^\d{12,13}$/.test(WHATSAPP_NUMERO)) return;
    var cartao = el('div', 'suporte');
    cartao.appendChild(el('p', null, 'Prefere falar com uma pessoa da nossa equipe?'));
    var link = el('a', 'botao-whats');
    link.href = linkWhatsApp(pergunta);
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.appendChild(icone('whatsapp', true));
    link.appendChild(document.createTextNode('Falar com o suporte no WhatsApp'));
    cartao.appendChild(link);
    areaMensagens.appendChild(cartao);
  }

  function desenharTudo() {
    while (areaMensagens.firstChild) areaMensagens.removeChild(areaMensagens.firstChild);
    desenharMensagem({ autor: 'agente', texto: TEXTO_BOAS_VINDAS });
    historico.forEach(desenharMensagem);
    rolarParaFim();
  }

  var indicador = null;
  function mostrarDigitando(sim) {
    if (sim && !indicador) {
      indicador = el('div', 'digitando');
      indicador.appendChild(el('span'));
      indicador.appendChild(el('span'));
      indicador.appendChild(el('span'));
      indicador.appendChild(el('span', 'so-leitor', 'Assistente digitando...'));
      areaMensagens.appendChild(indicador);
      rolarParaFim();
    } else if (!sim && indicador) {
      indicador.remove();
      indicador = null;
    }
  }

  // ---------- comunicação com a API ----------
  function requisitar(caminho, corpo, token) {
    var controle = window.AbortController ? new AbortController() : null;
    var timer = controle ? setTimeout(function () { controle.abort(); }, TEMPO_LIMITE_MS) : null;
    var cabecalhos = { 'Content-Type': 'application/json' };
    if (token) cabecalhos.Authorization = 'Bearer ' + token;
    return fetch(apiBase + caminho, {
      method: 'POST',
      headers: cabecalhos,
      body: JSON.stringify(corpo),
      credentials: 'omit',
      signal: controle ? controle.signal : undefined
    }).finally(function () { if (timer) clearTimeout(timer); });
  }

  // Token de sessão curto emitido pela nossa API (protege os créditos do LLM).
  // Se a API ainda não tiver /sessao (404), segue sem token.
  function obterToken(forcarNovo) {
    if (!forcarNovo) {
      var guardado = ler(CHAVE.token);
      if (guardado) return Promise.resolve(guardado);
    }
    return requisitar(CAMINHO_SESSAO, { session_id: sessionId }).then(function (r) {
      if (r.status === 404) return null;
      if (!r.ok) throw criarErro(r.status);
      return r.json().then(function (d) {
        var token = d && typeof d.token === 'string' ? d.token : null;
        if (token) gravar(CHAVE.token, token);
        return token;
      });
    });
  }

  function criarErro(status) {
    var e = new Error('HTTP ' + status);
    e.status = status;
    return e;
  }

  function perguntarNaApi(mensagem, tentouRenovar) {
    return obterToken(false).then(function (token) {
      return requisitar(CAMINHO_CHAT, { mensagem: mensagem, session_id: sessionId }, token);
    }).then(function (r) {
      if ((r.status === 401 || r.status === 403) && !tentouRenovar) {
        remover(CHAVE.token);
        return obterToken(true).then(function () { return perguntarNaApi(mensagem, true); });
      }
      if (!r.ok) throw criarErro(r.status);
      return r.json();
    }).then(function (d) {
      if (!d || typeof d.resposta !== 'string') throw new Error('resposta inválida');
      return { resposta: d.resposta.slice(0, MAX_TAMANHO_RESPOSTA), precisa_suporte: d.precisa_suporte === true };
    });
  }

  function perguntarNoDemo(mensagem) {
    return new Promise(function (resolve) {
      setTimeout(function () {
        var pedeHumano = /humano|atendente|pessoa|suporte|whats/i.test(mensagem);
        var semResposta = /xyz|não sei|teste suporte/i.test(mensagem);
        if (pedeHumano || semResposta) {
          resolve({
            resposta: pedeHumano
              ? 'Claro! Você pode falar com a nossa equipe pelo WhatsApp no botão abaixo.'
              : 'Não encontrei essa informação nos materiais do Saldo+. Se quiser, nossa equipe pode ajudar.',
            precisa_suporte: true
          });
        } else {
          resolve({
            resposta: '(Modo demonstração) Esta é uma resposta de exemplo para:\n**' + mensagem.slice(0, 120) + '**\n\n' +
              'Exemplo de lista:\n- Acesse o menu **Cursos**\n- Escolha a turma\n- Clique em **Iniciar**',
            precisa_suporte: false
          });
        }
      }, 900);
    });
  }

  function mensagemDeErro(erro) {
    if (erro && erro.status === 429) return 'Você enviou muitas mensagens seguidas. Aguarde um minuto e tente de novo.';
    if (erro && erro.status === 503) return 'O assistente está temporariamente indisponível. Tente mais tarde ou fale com o suporte.';
    if (erro && erro.name === 'AbortError') return 'A resposta demorou demais. Tente de novo em instantes.';
    return 'Não consegui me conectar agora. Tente de novo em instantes.';
  }

  // ---------- envio ----------
  var ocupado = false;

  function atualizarBotao() {
    botaoEnviar.disabled = ocupado || !campo.value.trim();
  }
  function ajustarAltura() {
    campo.style.height = 'auto';
    campo.style.height = Math.min(campo.scrollHeight, 110) + 'px';
  }
  function atualizarContador() {
    var n = campo.value.length;
    contador.textContent = n > TAMANHO_MAX_MENSAGEM * 0.8 ? n + '/' + TAMANHO_MAX_MENSAGEM : '';
    contador.className = 'contador' + (n >= TAMANHO_MAX_MENSAGEM ? ' alerta' : '');
  }

  function enviar() {
    var texto = campo.value.trim().slice(0, TAMANHO_MAX_MENSAGEM);
    if (!texto || ocupado) return;
    ocupado = true;
    campo.value = '';
    ajustarAltura();
    atualizarContador();
    atualizarBotao();

    var msgUsuario = { autor: 'usuario', texto: texto };
    historico.push(msgUsuario);
    salvarHistorico();
    desenharMensagem(msgUsuario);
    mostrarDigitando(true);
    rolarParaFim();

    var promessa = modoDemo ? perguntarNoDemo(texto) : perguntarNaApi(texto, false);
    promessa.then(function (r) {
      return { autor: 'agente', texto: r.resposta, suporte: r.precisa_suporte, pergunta: r.precisa_suporte ? texto : undefined };
    }, function (erro) {
      return { autor: 'agente', texto: mensagemDeErro(erro), suporte: true, pergunta: texto, erro: true };
    }).then(function (msgAgente) {
      mostrarDigitando(false);
      if (!msgAgente.erro) {
        historico.push(msgAgente);
        salvarHistorico();
      }
      desenharMensagem(msgAgente);
      rolarParaFim();
      ocupado = false;
      atualizarBotao();
      campo.focus();
    });
  }

  // ---------- abrir / fechar ----------
  var aberto = false;
  function abrir() {
    if (aberto) return;
    aberto = true;
    janela.classList.add('aberta');
    janela.setAttribute('aria-hidden', 'false');
    bolinha.setAttribute('aria-expanded', 'true');
    bolinha.setAttribute('aria-label', 'Fechar chat de ajuda do Saldo+');
    selo.hidden = true;
    gravar(CHAVE.visto, '1');
    rolarParaFim();
    setTimeout(function () { campo.focus(); }, 50);
  }
  function fechar(devolverFoco) {
    if (!aberto) return;
    aberto = false;
    janela.classList.remove('aberta');
    janela.setAttribute('aria-hidden', 'true');
    bolinha.setAttribute('aria-expanded', 'false');
    bolinha.setAttribute('aria-label', 'Abrir chat de ajuda do Saldo+');
    if (devolverFoco) bolinha.focus();
  }

  bolinha.addEventListener('click', function () { aberto ? fechar(false) : abrir(); });
  botaoFechar.addEventListener('click', function () { fechar(true); });
  janela.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') { e.stopPropagation(); fechar(true); }
  });
  formulario.addEventListener('submit', function (e) { e.preventDefault(); enviar(); });
  campo.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); enviar(); }
  });
  campo.addEventListener('input', function () {
    ajustarAltura();
    atualizarContador();
    atualizarBotao();
  });

  // ---------- só aparece nas rotas configuradas ----------
  function rotaPermitida() {
    if (rotas.indexOf('*') !== -1) return true;
    var hash = window.location.hash || '';
    return rotas.some(function (r) { return hash.indexOf(r) === 0; });
  }
  function aplicarRota() {
    var mostrar = rotaPermitida();
    host.style.display = mostrar ? '' : 'none';
    if (!mostrar) fechar(false);
  }
  window.addEventListener('hashchange', aplicarRota);
  window.addEventListener('popstate', aplicarRota);

  function iniciar() {
    document.body.appendChild(host);
    desenharTudo();
    aplicarRota();
    if (abrirAoCarregar && rotaPermitida()) abrir();
  }
  if (document.body) iniciar();
  else document.addEventListener('DOMContentLoaded', iniciar);
})();
