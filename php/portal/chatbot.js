/**
 * Chatbot Web Integrado conectado al Bot Unificado de Telegram VigíaSLP (E06 + E07)
 * y a la API central (E01 + E08 + E05). Tono institucional sobrio sin emojis.
 */

export const TELEGRAM_BOT_USERNAME = 'Vigia_Reporter_bot';
export const TELEGRAM_WEB_URL = `https://web.telegram.org/k/#@${TELEGRAM_BOT_USERNAME}`;
export const TELEGRAM_APP_URL = `https://t.me/${TELEGRAM_BOT_USERNAME}`;
export const TELEGRAM_BOT_URL = TELEGRAM_WEB_URL;

function urlTelegram(accion = '') {
  const esMovil = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || '');
  if (esMovil) {
    return accion ? `${TELEGRAM_APP_URL}?start=${encodeURIComponent(accion)}` : TELEGRAM_APP_URL;
  }
  return TELEGRAM_WEB_URL;
}

const REGLAS_CLASIFICADOR = {
  RTR: { nombre: 'Robo a transeúnte', publicable: true, kw: { transeunte: 4, asalto: 3, asaltaron: 4, peaton: 3, caminando: 2, cartera: 3, celular: 3, mochila: 2, arrebataron: 3, navaja: 3, pistola: 2, bolso: 2 } },
  RCH: { nombre: 'Robo a casa habitación', publicable: true, kw: { casa: 3, domicilio: 4, habitacion: 4, 'forzaron chapa': 4, chapa: 3, 'entraron a robar': 5, patio: 3, ventana: 2, cochera: 3, vivienda: 3 } },
  RVE: { nombre: 'Robo de vehículo', publicable: true, kw: { vehiculo: 4, auto: 3, carro: 3, camioneta: 3, motocicleta: 4, moto: 3, coche: 3, 'robaron mi auto': 5, 'robaron mi carro': 5, 'robaron la moto': 5, estacionado: 2 } },
  RAP: { nombre: 'Robo de autopartes', publicable: true, kw: { autopartes: 5, llantas: 4, rines: 4, bateria: 4, espejo: 3, espejos: 3, catalizador: 4, cristalazo: 4, estereo: 3, calaveras: 3 } },
  RNE: { nombre: 'Robo a negocio', publicable: true, kw: { negocio: 4, tienda: 4, local: 3, comercio: 4, 'caja registradora': 5, oxxo: 4, farmacia: 4, abarrotes: 4, empleados: 2, establecimiento: 3 } },
  RTP: { nombre: 'Robo en transporte público', publicable: true, kw: { 'transporte publico': 5, camion: 4, ruta: 3, urbano: 4, taxi: 3, uber: 3, didi: 3, pasajero: 3, 'bajando del camion': 5, parada: 2 } },
  LES: { nombre: 'Lesiones', publicable: true, kw: { lesiones: 5, lesionado: 4, golpearon: 4, golpiza: 4, herido: 4, rina: 4, pelea: 3, 'agresion fisica': 5, sangre: 3, navajazo: 4 } },
  DAN: { nombre: 'Daño en propiedad ajena', publicable: true, kw: { dano: 3, 'propiedad ajena': 5, grafiti: 4, vandalismo: 4, 'vidrios rotos': 4, 'rompieron vidrios': 4, quemaron: 4, fachada: 3, rayaron: 3, destrozos: 4 } },
  FRA: { nombre: 'Fraude / Extorsión', publicable: true, kw: { fraude: 5, extorsion: 5, llamada: 2, deposito: 3, transferencia: 3, estafa: 4, engano: 3, 'secuestro virtual': 5, 'cobro de piso': 5, 'amenaza telefonica': 4 } },
  ACO: { nombre: 'Acoso', publicable: true, kw: { acoso: 5, acosando: 5, siguiendo: 4, hostigamiento: 4, intimidacion: 4, persecucion: 3, persiguiendo: 4, acechando: 4 } },
  SOS: { nombre: 'Actividad sospechosa', publicable: true, kw: { sospechoso: 5, sospechosa: 5, merodeando: 4, vigilando: 4, 'sin placas': 4, 'tomando fotos': 3, 'sujetos extranos': 4, ronda: 2 } },
  VFS: { nombre: 'Violencia familiar o sexual', publicable: false, kw: { 'violencia familiar': 6, 'violencia domestica': 6, 'violencia sexual': 6, 'agresion sexual': 6, 'abuso sexual': 6, violacion: 6, tocamientos: 5, pareja: 3, esposo: 3, esposa: 3, 'golpes en casa': 5, 'maltrato infantil': 5 } },
};

function normalizar(texto) {
  return String(texto || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function escaparRegex(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

export function clasificarTexto(descripcion) {
  const norm = normalizar(descripcion);
  let mejor = 'SOS';
  let mejorPuntaje = 0;

  for (const [clave, info] of Object.entries(REGLAS_CLASIFICADOR)) {
    let pts = 0;
    for (const [pal, peso] of Object.entries(info.kw)) {
      const re = new RegExp(`(?<!\\w)${escaparRegex(normalizar(pal))}(?!\\w)`);
      if (re.test(norm)) pts += peso;
    }
    if (pts > mejorPuntaje || (pts > 0 && pts === mejorPuntaje && clave === 'VFS')) {
      mejorPuntaje = pts;
      mejor = clave;
    }
  }
  const sel = REGLAS_CLASIFICADOR[mejor];
  return { clave: mejor, nombre: sel.nombre, publicable: sel.publicable, puntaje: mejorPuntaje };
}

export function iniciarChatbot({ api, alIrAReportar, alIrATablero, alIrAMapa, alIrAConsultar }) {
  const fab = document.getElementById('chatbot-fab');
  const panel = document.getElementById('chatbot-panel');
  const btnCerrar = document.getElementById('chatbot-cerrar');
  const contenedorMsg = document.getElementById('chatbot-mensajes');
  const form = document.getElementById('chatbot-form');
  const input = document.getElementById('chatbot-input');

  let iniciado = false;

  function agregarMensaje(texto, quien = 'bot', acciones = []) {
    const div = document.createElement('div');
    div.className = `msg msg-${quien}`;
    div.textContent = texto;

    if (acciones.length) {
      const wrap = document.createElement('div');
      wrap.className = 'msg-acciones';
      for (const acc of acciones) {
        if (acc.href) {
          const a = document.createElement('a');
          a.className = 'msg-accion-btn';
          a.href = acc.href;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.textContent = acc.texto;
          wrap.append(a);
        } else {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'msg-accion-btn';
          b.textContent = acc.texto;
          b.onclick = acc.onClick;
          wrap.append(b);
        }
      }
      div.append(wrap);
    }

    contenedorMsg.append(div);
    contenedorMsg.scrollTop = contenedorMsg.scrollHeight;
  }

  function abrir() {
    panel.hidden = false;
    fab.setAttribute('aria-expanded', 'true');
    if (!iniciado) {
      iniciado = true;
      agregarMensaje(
        'Asistente VigíaSLP (Módulos E06 + E07) conectado a @Vigia_Reporter_bot.\n\n' +
        'Utiliza los comandos rápidos inferiores (/reportar, /mireporte, /delitos, /novedades, /alertas, /ayuda) o describe un incidente para clasificarlo.',
        'bot',
        [
          { texto: 'Telegram Web ↗', href: TELEGRAM_WEB_URL },
          { texto: 'App Telegram ↗', href: TELEGRAM_APP_URL },
          ...(typeof alIrAMapa === 'function' ? [{ texto: 'Mapa E03', onClick: () => { alIrAMapa(); cerrar(); } }] : []),
          { texto: 'Tablero E04', onClick: () => { alIrATablero(); cerrar(); } },
        ]
      );
    }
    input.focus();
  }

  function cerrar() {
    panel.hidden = true;
    fab.setAttribute('aria-expanded', 'false');
  }

  function alternar() {
    if (panel.hidden) abrir();
    else cerrar();
  }

  async function procesarEntrada(rawTexto) {
    const texto = rawTexto.trim();
    if (!texto) return;
    agregarMensaje(texto, 'user');

    const partes = texto.split(/\s+/);
    const cmd = partes[0].toLowerCase();

    if (cmd === '/start' || cmd === '/ayuda') {
      agregarMensaje(
        'Líneas oficiales SLP: 911 (Emergencias) · 089 (Denuncia Anónima) · 800 911 2000.\n\n' +
        'Comandos disponibles (E06 + E07):\n' +
        '- /reportar — Clasificar o iniciar un reporte ciudadano\n' +
        '- /mireporte <folio> — Consultar estado de moderación (E08)\n' +
        '- /delitos — Catálogo oficial de 12 delitos (E01)\n' +
        '- /novedades — Reportes validados recientes en SLP Centro (E07)\n' +
        '- /alertas — Configurar alertas por zona en Telegram (250/500/1000 m)',
        'bot',
        [{ texto: 'Abrir bot en Telegram ↗', href: urlTelegram('ayuda') }]
      );
      return;
    }

    if (cmd === '/delitos') {
      try {
        const { delitos } = await api.getCatalogo();
        const lista = delitos
          .map((d) =>
            d.clave === 'VFS'
              ? `- ${d.clave} — ${d.nombre} (Confidencial · 911/089)`
              : `- ${d.clave} — ${d.nombre}`
          )
          .join('\n');
        agregarMensaje(`Catálogo oficial activo (API Central E01):\n\n${lista}`, 'bot');
      } catch (e) {
        agregarMensaje(`Error al consultar el catálogo en la API: ${e.message}`, 'bot');
      }
      return;
    }

    if (cmd === '/mireporte') {
      const folio = (partes[1] || '').trim().toUpperCase();
      if (!folio) {
        agregarMensaje('Indica el folio que deseas consultar. Ejemplo: /mireporte VS-88C21C99A9 o /mireporte VSLP-TG-0001');
        return;
      }
      try {
        const est = await api.consultarFolio(folio);
        agregarMensaje(
          `Estado del reporte ${est.folio}:\n- Estatus: ${est.estado_etiqueta || est.estado} (${est.estado})\n- Fuente: API Central E01 / Moderación E08`,
          'bot',
          [{ texto: 'Ver detalle en portal', onClick: () => { alIrAConsultar(est.folio); cerrar(); } }]
        );
      } catch (e) {
        agregarMensaje(`No se encontró el folio ${folio}: ${e.message}`, 'bot');
      }
      return;
    }

    if (cmd === '/novedades') {
      try {
        const res = await api.reportesRadio(22.1515, -100.9763, 2000);
        const total = res?.meta?.total ?? (res?.datos || []).length;
        const items = (res?.datos || []).slice(0, 5);
        const detalle = items.length
          ? items
              .map((r) => {
                const nom = REGLAS_CLASIFICADOR[r.tipo]?.nombre || r.tipo;
                return `- ${nom} (${r.tipo}) · ${String(r.fecha_hecho || '').slice(0, 10)} · ${r.folio}`;
              })
              .join('\n')
          : '- Sin reportes validados recientes en este radio.';
        agregarMensaje(
          `Novedades recientes (Centro SLP · radio 2000 m):\nTotal validados: ${total}\n\n${detalle}\n\nNota: Reportes ciudadanos colaborativos; no constituyen cifras oficiales.`,
          'bot',
          [
            { texto: 'Configurar zona en Telegram ↗', href: urlTelegram('alertas') },
            ...(typeof alIrAMapa === 'function' ? [{ texto: 'Ver en Mapa E03', onClick: () => { alIrAMapa(); cerrar(); } }] : []),
            { texto: 'Ir al Tablero E04', onClick: () => { alIrATablero(); cerrar(); } },
          ]
        );
      } catch (e) {
        agregarMensaje(`Error al consultar novedades: ${e.message}`, 'bot');
      }
      return;
    }

    if (cmd === '/alertas') {
      agregarMensaje(
        'Alertas por Zona (Módulo E07):\n\n' +
        'Para recibir notificaciones automáticas en Telegram cuando ocurran incidentes dentro de 250 m, 500 m o 1000 m de tu ubicación o colonia, activa tu suscripción directamente en el Bot Unificado:',
        'bot',
        [
          { texto: 'Activar /alertas en Telegram ↗', href: urlTelegram('alertas') },
          { texto: 'Consultar /novedades aquí', onClick: () => procesarEntrada('/novedades') },
        ]
      );
      return;
    }

    if (cmd === '/reportar') {
      agregarMensaje(
        'Reporte Ciudadano (Módulos E06 / E02):\n\n' +
        'Describe brevemente el incidente para clasificarlo automáticamente, completa el asistente web o envía tu reporte anónimo desde Telegram:',
        'bot',
        [
          { texto: 'Abrir asistente web', onClick: () => { alIrAReportar(); cerrar(); } },
          { texto: 'Reportar en Telegram ↗', href: urlTelegram('reportar') },
        ]
      );
      return;
    }

    const clas = clasificarTexto(texto);
    if (clas.clave === 'VFS') {
      agregarMensaje(
        'Protocolo Confidencial — Violencia familiar o sexual (VFS):\n\n' +
        'Este caso no se publica en el mapa para proteger tu seguridad.\n' +
        '- 911 — Emergencias (24/7)\n' +
        '- 089 — Denuncia Anónima\n' +
        '- 800 911 2000 — Línea Nacional contra la Violencia\n' +
        '- 444 814 1400 — IMES San Luis Potosí',
        'bot',
        [{ texto: 'Canalización en Telegram ↗', href: urlTelegram('reportar') }]
      );
      return;
    }

    agregarMensaje(
      `Clasificación sugerida (Motor E06): ${clas.nombre} (${clas.clave}).\n\nSelecciona cómo deseas continuar:`,
      'bot',
      [
        { texto: `Registrar ${clas.clave} en portal`, onClick: () => { alIrAReportar(clas.clave, texto); cerrar(); } },
        { texto: 'Continuar en Telegram ↗', href: urlTelegram('reportar') },
      ]
    );
  }

  fab.addEventListener('click', alternar);
  btnCerrar.addEventListener('click', cerrar);
  document.getElementById('btn-abrir-chatbot-nav')?.addEventListener('click', abrir);
  document.getElementById('btn-abrir-chatbot-hero')?.addEventListener('click', abrir);
  document.getElementById('btn-abrir-chatbot-card')?.addEventListener('click', abrir);

  document.querySelectorAll('.chip-cmd').forEach((chip) => {
    chip.addEventListener('click', () => procesarEntrada(chip.dataset.cmd || ''));
  });

  form.addEventListener('submit', (ev) => {
    ev.preventDefault();
    const val = input.value;
    input.value = '';
    procesarEntrada(val);
  });

  return { abrir, cerrar };
}
