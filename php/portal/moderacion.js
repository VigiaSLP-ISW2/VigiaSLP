/**
 * Consola de Moderación / Mantenimiento E08 (Maestro-Detalle) en Dark Mode Enterprise.
 * Compartida entre la pestaña nativa del Portal Web (#moderacion) y la vista /moderacion/.
 */

const ETQ = {
  pendiente: 'Recibido',
  en_revision: 'En revisión',
  validado: 'Validado',
  rechazado: 'Rechazado',
  duplicado: 'Duplicado',
};

function badgeHTML(estado, etiqueta) {
  const est = String(estado || 'pendiente');
  const txt = etiqueta || ETQ[est] || est;
  const span = document.createElement('span');
  span.className = `badge-estado ${est}`;
  span.textContent = txt;
  return span;
}

export function iniciarConsolaModeracion({ apiBase = 'api/v1', alCambiarDatos = null } = {}) {
  const base = String(apiBase).replace(/\/+$/, '');
  const $ = (id) => document.getElementById(id);

  let token = '';
  let usuarioActual = '';
  let rolActual = '';
  let actual = null;
  let pagina = 1;
  let totalPag = 1;
  let timerAuto = null;
  let sincronizando = false;
  let firmaCola = '';
  let firmaAuditoria = '';
  let foliosConocidos = new Set();
  let colaCargadaUnaVez = false;
  let blobUrlsActivos = [];
  const AUTO_REFRESH_MS = 5000;

  const boxMsg = $('mod-mensaje');

  function liberarBlobUrls() {
    for (const url of blobUrlsActivos) {
      try { URL.revokeObjectURL(url); } catch { /* noop */ }
    }
    blobUrlsActivos = [];
  }

  function cerrarLightbox() {
    const lb = $('mod-lightbox');
    if (lb) lb.hidden = true;
    const img = $('mod-lightbox-img');
    if (img) img.removeAttribute('src');
  }

  function abrirLightbox(url, titulo) {
    const lb = $('mod-lightbox');
    const img = $('mod-lightbox-img');
    const tit = $('mod-lightbox-titulo');
    if (!lb || !img) return;
    img.src = url;
    if (tit) tit.textContent = titulo || 'Evidencia fotográfica';
    lb.hidden = false;
  }

  function horaActualTexto() {
    const d = new Date();
    const pad = (n) => String(n).padStart(2, '0');
    return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  }

  function actualizarEstadoVivo(texto, destacar = false) {
    const el = $('mod-live-status');
    if (!el) return;
    el.textContent = texto;
    el.classList.toggle('alerta-nueva', Boolean(destacar));
  }

  function esPanelVisible() {
    if (!token || document.hidden) return false;
    const vista = $('vista-moderacion');
    return !vista || !vista.hidden;
  }

  function detenerAutoRefresco() {
    if (timerAuto) {
      clearInterval(timerAuto);
      timerAuto = null;
    }
  }

  function iniciarAutoRefresco() {
    detenerAutoRefresco();
    timerAuto = setInterval(() => {
      if (esPanelVisible()) refrescarEnVivo(false);
    }, AUTO_REFRESH_MS);
  }

  function mostrarMensaje(texto = '', tipo = 'info') {
    if (!boxMsg) return;
    if (!texto) {
      boxMsg.hidden = true;
      boxMsg.textContent = '';
      return;
    }
    boxMsg.className = `alerta alerta-${tipo}`;
    boxMsg.textContent = texto;
    boxMsg.hidden = false;
  }

  function limpiarSesion() {
    detenerAutoRefresco();
    liberarBlobUrls();
    cerrarLightbox();
    token = '';
    usuarioActual = '';
    rolActual = '';
    actual = null;
    pagina = 1;
    firmaCola = '';
    firmaAuditoria = '';
    foliosConocidos = new Set();
    colaCargadaUnaVez = false;
    if ($('mod-clave')) $('mod-clave').value = '';
    if ($('mod-login-wrap')) $('mod-login-wrap').hidden = false;
    if ($('mod-sesion-wrap')) $('mod-sesion-wrap').hidden = true;
    if ($('mod-privado')) $('mod-privado').hidden = true;
    if ($('mod-cola')) $('mod-cola').replaceChildren();
    if ($('mod-auditoria')) $('mod-auditoria').replaceChildren();
    mostrarVacioInspector();
  }

  function mostrarVacioInspector() {
    actual = null;
    liberarBlobUrls();
    cerrarLightbox();
    const insp = $('mod-inspector');
    if (insp) insp.classList.remove('activo');
    if ($('mod-inspector-vacio')) $('mod-inspector-vacio').hidden = false;
    if ($('mod-detalle-contenido')) $('mod-detalle-contenido').hidden = true;
    if ($('mod-evidencias')) $('mod-evidencias').replaceChildren();
    document.querySelectorAll('#mod-cola tr.fila-activa').forEach((tr) => tr.classList.remove('fila-activa'));
  }

  async function cargarEvidenciasReporte(folio, evidencias) {
    const cont = $('mod-evidencias');
    if (!cont) return;
    liberarBlobUrls();
    cont.replaceChildren();

    const lista = Array.isArray(evidencias) ? evidencias : [];
    if ($('mod-det-evidencias-cnt')) {
      $('mod-det-evidencias-cnt').textContent = lista.length
        ? `${lista.length} archivo(s) · sin EXIF`
        : '0';
    }
    if (!lista.length) {
      const vacio = document.createElement('div');
      vacio.className = 'mod-evidencia-vacio';
      vacio.textContent = 'Sin evidencias fotográficas adjuntas en este reporte.';
      cont.append(vacio);
      return;
    }

    for (let i = 0; i < lista.length; i += 1) {
      const ev = lista[i];
      const card = document.createElement('div');
      card.className = 'mod-evidencia-card cargando';
      card.textContent = `Cargando evidencia ${i + 1}…`;
      cont.append(card);

      try {
        const resp = await fetch(
          `${base}/moderacion/reportes/${encodeURIComponent(folio)}/evidencias/${encodeURIComponent(ev.id)}`,
          { headers: { Authorization: `Bearer ${token}` } }
        );
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const blob = await resp.blob();
        const url = URL.createObjectURL(blob);

        // Si el moderador cambió de expediente mientras descargaba, liberar inmediatamente
        if (!actual || actual.folio !== folio) {
          URL.revokeObjectURL(url);
          return;
        }
        blobUrlsActivos.push(url);

        const ext = ev.mime === 'image/png' ? 'PNG' : 'JPG';
        const kb = Math.max(1, Math.round(Number(ev.tamano_bytes || 0) / 1024));
        const titulo = `${folio} · Evidencia ${i + 1} (${ext}, ${kb} KB)`;

        card.className = 'mod-evidencia-card';
        card.replaceChildren();

        const img = document.createElement('img');
        img.src = url;
        img.alt = titulo;
        img.loading = 'lazy';

        const pie = document.createElement('div');
        pie.className = 'mod-evidencia-pie';
        pie.innerHTML = `<span class="mono">${ext} · ${kb} KB</span><span>Ampliar</span>`;

        card.append(img, pie);
        card.addEventListener('click', () => abrirLightbox(url, titulo));
      } catch {
        card.className = 'mod-evidencia-card error';
        card.textContent = `No se pudo cargar la evidencia #${ev.id}.`;
      }
    }
  }

  async function pedirAuth(ruta, method = 'GET', body = null) {
    const headers = { Accept: 'application/json', Authorization: `Bearer ${token}` };
    if (body !== null) headers['Content-Type'] = 'application/json';
    const r = await fetch(`${base}${ruta}`, {
      method,
      headers,
      ...(body !== null ? { body: JSON.stringify(body) } : {}),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      if (r.status === 401 || r.status === 403) {
        limpiarSesion();
        throw new Error(
          r.status === 401
            ? 'Sesión vencida o no autorizada. Inicia sesión nuevamente.'
            : 'Tu rol no tiene permisos para esta operación.'
        );
      }
      throw new Error(
        r.status === 429
          ? 'Demasiadas peticiones. Espera unos minutos antes de reintentar.'
          : d?.error?.mensaje || `Error HTTP ${r.status}`
      );
    }
    return d;
  }

  async function iniciarSesion(usuario, password) {
    const r = await fetch(`${base}/auth/login`, {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify({ usuario, password }),
    });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) {
      throw new Error(
        r.status === 429
          ? 'Bloqueo temporal de seguridad (E09): superaste 5 intentos fallidos de inicio de sesión. Espera 15 minutos antes de volver a intentar.'
          : d?.error?.mensaje || `Error HTTP ${r.status}`
      );
    }
    if (!['moderador', 'administrador'].includes(d.rol)) {
      throw new Error('La cuenta no tiene rol de moderación o administración.');
    }
    token = d.token;
    usuarioActual = usuario;
    rolActual = d.rol;
    return d;
  }

  async function cargarCatalogoFiltro() {
    const sel = $('mod-filtro-tipo');
    if (!sel || sel.options.length > 1) return;
    try {
      const r = await fetch(`${base}/catalogos/tipos-delito?por_pagina=100`);
      const d = await r.json();
      for (const t of d.datos || []) {
        const opt = document.createElement('option');
        opt.value = t.clave;
        opt.textContent = `${t.clave} · ${t.nombre}`;
        sel.append(opt);
      }
    } catch {
      /* sin catálogo */
    }
  }

  async function cargarCola({ silencioso = false } = {}) {
    const q = new URLSearchParams({ pagina: String(pagina), por_pagina: '15' });
    const est = $('mod-filtro-estado')?.value || '';
    const tip = $('mod-filtro-tipo')?.value || '';
    const ord = $('mod-filtro-orden')?.value || 'recientes';
    if (est) q.set('estado', est);
    if (tip) q.set('tipo', tip);
    if (ord) q.set('orden', ord);

    const d = await pedirAuth(`/moderacion/reportes?${q}`);
    const datos = Array.isArray(d.datos) ? d.datos : [];
    const nuevaFirma = JSON.stringify([
      d.meta?.total ?? 0,
      pagina,
      est,
      tip,
      ord,
      datos.map((r) => [r.folio, r.estado, r.evidencias_count ?? 0]),
    ]);

    if (silencioso && nuevaFirma === firmaCola) {
      actualizarEstadoVivo(`En vivo · ${horaActualTexto()}`, false);
      return 0;
    }

    const nuevosFolios = new Set();
    if (colaCargadaUnaVez && silencioso) {
      for (const r of datos) {
        if (!foliosConocidos.has(r.folio)) nuevosFolios.add(r.folio);
      }
    }
    for (const r of datos) foliosConocidos.add(r.folio);
    colaCargadaUnaVez = true;
    firmaCola = nuevaFirma;

    const tbody = $('mod-cola');
    tbody.replaceChildren();

    totalPag = Math.max(1, Math.ceil((d.meta?.total || 0) / (d.meta?.por_pagina || 15)));
    $('mod-pag-info').textContent = `Página ${pagina} de ${totalPag} · ${d.meta?.total ?? 0} reportes`;
    $('mod-btn-ant').disabled = pagina <= 1;
    $('mod-btn-sig').disabled = pagina >= totalPag;

    if (!datos.length) {
      const tr = document.createElement('tr');
      tr.innerHTML = '<td colspan="6" style="text-align:center;color:#94a3b8;padding:18px;">No hay reportes con los filtros seleccionados.</td>';
      tbody.append(tr);
      actualizarEstadoVivo(`En vivo · ${horaActualTexto()}`, false);
      return 0;
    }

    for (const r of datos) {
      const tr = document.createElement('tr');
      tr.dataset.folio = r.folio;
      tr.style.cursor = 'pointer';
      if (actual && actual.folio === r.folio) tr.classList.add('fila-activa');
      if (nuevosFolios.has(r.folio)) tr.classList.add('fila-nueva');

      const tdFolio = document.createElement('td');
      tdFolio.className = 'mono';
      tdFolio.style.color = '#f4f4f5';
      tdFolio.style.fontWeight = '600';
      tdFolio.textContent = r.folio;
      if (Number(r.evidencias_count || 0) > 0) {
        const tag = document.createElement('span');
        tag.className = 'tag-evidencia';
        tag.textContent = `${r.evidencias_count} IMG`;
        tdFolio.append(tag);
      }

      const tdTipo = document.createElement('td');
      tdTipo.textContent = r.tipo;

      const tdCanal = document.createElement('td');
      tdCanal.textContent = r.canal;

      const tdFecha = document.createElement('td');
      tdFecha.className = 'mono';
      tdFecha.textContent = String(r.fecha_hecho || '').slice(0, 16);

      const tdEst = document.createElement('td');
      tdEst.append(badgeHTML(r.estado, r.estado_etiqueta));

      const tdAcc = document.createElement('td');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-outline btn-sm';
      btn.textContent = 'Abrir';
      btn.addEventListener('click', (ev) => {
        ev.stopPropagation();
        ejecutar(() => abrirReporte(r.folio));
      });
      tdAcc.append(btn);

      tr.addEventListener('click', () => ejecutar(() => abrirReporte(r.folio)));
      tr.append(tdFolio, tdTipo, tdCanal, tdFecha, tdEst, tdAcc);
      tbody.append(tr);
    }

    if (nuevosFolios.size > 0) {
      actualizarEstadoVivo(`+${nuevosFolios.size} nuevo(s) · ${horaActualTexto()}`, true);
    } else {
      actualizarEstadoVivo(`En vivo · ${horaActualTexto()}`, false);
    }
    return nuevosFolios.size;
  }

  async function cargarAuditoria({ silencioso = false } = {}) {
    const filtroFolio = ($('mod-aud-folio')?.value || '').trim().toUpperCase();
    const q = new URLSearchParams({ por_pagina: '25' });
    if (filtroFolio) q.set('folio', filtroFolio);

    const d = await pedirAuth(`/moderacion/auditoria?${q}`);
    const datos = Array.isArray(d.datos) ? d.datos : [];
    const nuevaFirma = JSON.stringify([filtroFolio, datos.map((r) => [r.fecha, r.folio, r.estado_nuevo])]);
    if (silencioso && nuevaFirma === firmaAuditoria) return;
    firmaAuditoria = nuevaFirma;

    const tbody = $('mod-auditoria');
    tbody.replaceChildren();

    if (!datos.length) {
      const tr = document.createElement('tr');
      tr.innerHTML = '<td colspan="6" style="text-align:center;color:#94a3b8;padding:16px;">Sin registros en la bitácora.</td>';
      tbody.append(tr);
      return;
    }

    for (const r of datos) {
      const tr = document.createElement('tr');

      const tdFecha = document.createElement('td');
      tdFecha.className = 'mono';
      tdFecha.textContent = String(r.fecha || '').slice(0, 19).replace('T', ' ');

      const tdFolio = document.createElement('td');
      tdFolio.className = 'mono';
      tdFolio.style.color = '#e4e4e7';
      tdFolio.textContent = r.folio;

      const tdMod = document.createElement('td');
      tdMod.textContent = r.moderador;

      const tdAnt = document.createElement('td');
      tdAnt.append(badgeHTML(r.estado_anterior));

      const tdNue = document.createElement('td');
      tdNue.append(badgeHTML(r.estado_nuevo));

      const tdMot = document.createElement('td');
      tdMot.textContent = r.motivo || '—';

      tr.append(tdFecha, tdFolio, tdMod, tdAnt, tdNue, tdMot);
      tbody.append(tr);
    }
  }

  async function refrescarEnVivo(forzar = false) {
    if (!token || sincronizando) return;
    if (!forzar && !esPanelVisible()) return;
    sincronizando = true;
    try {
      await Promise.all([
        cargarCola({ silencioso: true }),
        cargarAuditoria({ silencioso: true }),
      ]);
    } catch {
      /* En modo silencioso ignorar microcortes; 401/403 ya cierra sesión en pedirAuth */
    } finally {
      sincronizando = false;
    }
  }

  async function abrirReporte(folio) {
    const insp = $('mod-inspector');
    $('mod-inspector-vacio').hidden = true;
    $('mod-detalle-contenido').hidden = false;
    insp.classList.add('activo');

    // Resaltar fila seleccionada en la tabla inmediatamente
    document.querySelectorAll('#mod-cola tr').forEach((tr) => {
      tr.classList.toggle('fila-activa', tr.dataset.folio === folio);
    });

    $('mod-det-folio').textContent = `Cargando ${folio}…`;
    $('mod-det-desc').textContent = 'Consultando detalle en la API central…';

    if (window.innerWidth < 1080) {
      insp.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }

    let d = await pedirAuth(`/moderacion/reportes/${encodeURIComponent(folio)}`);
    actual = d.datos;

    let avisoTransicion = '';
    if (actual.estado === 'pendiente') {
      const resRev = await pedirAuth(`/moderacion/reportes/${encodeURIComponent(folio)}/estado`, 'POST', {
        estado: 'en_revision',
        motivo: '',
      });
      d = await pedirAuth(`/moderacion/reportes/${encodeURIComponent(folio)}`);
      actual = d.datos;
      const notaCorreoRev = resRev?.correo_notificado
        ? ' Notificación "En revisión" enviada por correo.'
        : '';
      avisoTransicion = `Reporte ${folio} tomado automáticamente en revisión (RF-08.3).${notaCorreoRev}`;
      await Promise.all([cargarCola(), cargarAuditoria()]);
    }

    // Re-resaltar fila tras refrescar la cola
    document.querySelectorAll('#mod-cola tr').forEach((tr) => {
      tr.classList.toggle('fila-activa', tr.dataset.folio === actual.folio);
    });

    $('mod-det-folio').textContent = actual.folio;
    const wrapBadge = $('mod-det-badge');
    wrapBadge.replaceChildren(badgeHTML(actual.estado, actual.estado_etiqueta));

    $('mod-det-tipo').textContent = `${actual.tipo} · ${actual.tipo_nombre || ''}`;
    $('mod-det-canal').textContent = actual.canal;
    $('mod-det-fecha').textContent = actual.fecha_hecho || '—';
    $('mod-det-creado').textContent = actual.creado_en || '—';
    $('mod-det-coords').textContent =
      actual.lat !== null && actual.lon !== null
        ? `${Number(actual.lat).toFixed(5)}, ${Number(actual.lon).toFixed(5)}`
        : 'N/D';
    $('mod-det-desc').textContent = actual.descripcion || '(Sin descripción)';
    $('mod-det-geo').textContent = 'Resolviendo colonia E05…';
    if ($('mod-det-modalidad')) {
      $('mod-det-modalidad').textContent = actual.modalidad === 'identificado'
        ? `Identificado (${actual.correo_enmascarado || 'correo activo'})`
        : 'Anónimo';
    }
    cargarEvidenciasReporte(actual.folio, actual.evidencias);

    // Mostrar formulario de decisión si está en revisión, o estado final si ya se resolvió
    const enRev = actual.estado === 'en_revision';
    $('mod-form-decision').hidden = !enRev;
    $('mod-estado-final-aviso').hidden = enRev;
    if (!enRev) {
      $('mod-estado-final-aviso').textContent = `Este reporte ya cuenta con resolución final (${actual.estado_etiqueta || actual.estado}) y no puede reabrirse.`;
    } else {
      $('mod-motivo').value = '';
    }

    // Cargar duplicados y geocodificación inversa E05 en paralelo
    const dupLista = $('mod-duplicados');
    dupLista.replaceChildren();
    const [dupRes, geoRes] = await Promise.allSettled([
      pedirAuth(`/moderacion/reportes/${encodeURIComponent(actual.folio)}/duplicados`),
      actual.lat !== null && actual.lon !== null
        ? fetch(`${base}/geo/inversa?lat=${encodeURIComponent(actual.lat)}&lon=${encodeURIComponent(actual.lon)}`).then((r) => r.json())
        : Promise.resolve(null),
    ]);

    if (geoRes.status === 'fulfilled' && geoRes.value) {
      const col = geoRes.value?.colonia?.nombre || 'Fuera de polígono';
      const ageb = geoRes.value?.ageb?.clave || 'N/D';
      $('mod-det-geo').textContent = `${col} · AGEB ${ageb}`;
    } else {
      $('mod-det-geo').textContent = 'San Luis Potosí';
    }

    if (dupRes.status === 'fulfilled' && Array.isArray(dupRes.value?.datos) && dupRes.value.datos.length) {
      for (const item of dupRes.value.datos) {
        const li = document.createElement('li');
        li.className = 'mod-dup-item';
        const info = document.createElement('span');
        info.innerHTML = `<strong class="mono" style="color:#f4f4f5;">${item.folio}</strong> · ${item.estado_etiqueta} · ${item.distancia_m} m · ${item.diferencia_min} min`;
        const bVer = document.createElement('button');
        bVer.type = 'button';
        bVer.className = 'btn btn-outline btn-sm';
        bVer.textContent = 'Ver';
        bVer.addEventListener('click', () => ejecutar(() => abrirReporte(item.folio)));
        li.append(info, bVer);
        dupLista.append(li);
      }
    } else {
      const li = document.createElement('li');
      li.className = 'mod-dup-item';
      li.style.color = '#94a3b8';
      li.textContent = 'Sin candidatos a duplicado (< 100 m y < 2 h).';
      dupLista.append(li);
    }

    if (avisoTransicion) {
      mostrarMensaje(avisoTransicion, 'info');
    }
  }

  async function ejecutar(fn) {
    try {
      mostrarMensaje('');
      await fn();
    } catch (e) {
      mostrarMensaje(e.message || 'Ocurrió un error al comunicarse con la API.', 'error');
    }
  }

  // Eventos
  $('mod-form-login')?.addEventListener('submit', (ev) => {
    ev.preventDefault();
    ejecutar(async () => {
      const u = $('mod-usuario').value.trim();
      const p = $('mod-clave').value;
      const d = await iniciarSesion(u, p);
      $('mod-clave').value = '';
      $('mod-login-wrap').hidden = true;
      $('mod-sesion-wrap').hidden = false;
      $('mod-sesion-etiqueta').textContent = `${u} · Rol: ${d.rol}`;
      $('mod-privado').hidden = false;
      pagina = 1;
      firmaCola = '';
      firmaAuditoria = '';
      foliosConocidos = new Set();
      colaCargadaUnaVez = false;
      mostrarVacioInspector();
      await Promise.all([cargarCatalogoFiltro(), cargarCola(), cargarAuditoria()]);
      iniciarAutoRefresco();
      mostrarMensaje(`Sesión iniciada correctamente como ${u} (${d.rol}). Sincronización automática activa cada 5 s.`, 'ok');
    });
  });

  $('mod-btn-salir')?.addEventListener('click', () => {
    limpiarSesion();
    mostrarMensaje('Sesión cerrada.', 'info');
  });

  const aplicarFiltrosCola = () => {
    pagina = 1;
    firmaCola = '';
    colaCargadaUnaVez = false;
    ejecutar(cargarCola);
  };
  $('mod-btn-filtrar')?.addEventListener('click', aplicarFiltrosCola);
  $('mod-filtro-estado')?.addEventListener('change', () => { if (token) aplicarFiltrosCola(); });
  $('mod-filtro-tipo')?.addEventListener('change', () => { if (token) aplicarFiltrosCola(); });
  $('mod-filtro-orden')?.addEventListener('change', () => { if (token) aplicarFiltrosCola(); });

  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && esPanelVisible()) {
      refrescarEnVivo(true);
    }
  });

  $('mod-btn-ant')?.addEventListener('click', () => {
    if (pagina > 1) {
      pagina--;
      ejecutar(cargarCola);
    }
  });

  $('mod-btn-sig')?.addEventListener('click', () => {
    if (pagina < totalPag) {
      pagina++;
      ejecutar(cargarCola);
    }
  });

  $('mod-btn-cerrar-detalle')?.addEventListener('click', mostrarVacioInspector);
  $('mod-lightbox-cerrar')?.addEventListener('click', cerrarLightbox);
  $('mod-lightbox')?.addEventListener('click', (ev) => {
    if (ev.target === $('mod-lightbox')) cerrarLightbox();
  });
  document.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && $('mod-lightbox') && !$('mod-lightbox').hidden) {
      cerrarLightbox();
    }
  });

  document.querySelectorAll('.chip-motivo').forEach((chip) => {
    chip.addEventListener('click', () => {
      const ta = $('mod-motivo');
      if (ta) ta.value = chip.dataset.motivo || '';
    });
  });

  $('mod-form-decision')?.addEventListener('submit', (ev) => {
    ev.preventDefault();
    if (!actual) return;
    ejecutar(async () => {
      const destino = $('mod-destino').value;
      const motivo = $('mod-motivo').value.trim();
      if (!motivo) {
        mostrarMensaje('El motivo es obligatorio para registrar la resolución final.', 'error');
        return;
      }
      const resEst = await pedirAuth(`/moderacion/reportes/${encodeURIComponent(actual.folio)}/estado`, 'POST', {
        estado: destino,
        motivo,
      });
      const esIdentificado = actual.modalidad === 'identificado';
      await Promise.all([cargarCola(), cargarAuditoria(), abrirReporte(actual.folio)]);
      let sufijoCorreo = '';
      if (resEst?.correo_notificado) {
        sufijoCorreo = ' Notificación enviada por correo al ciudadano.';
      } else if (esIdentificado) {
        const det = resEst?.correo_detalle ? ` (${resEst.correo_estado}: ${resEst.correo_detalle})` : ` (${resEst?.correo_estado || 'sin detalle'})`;
        sufijoCorreo = ` Correo NO enviado${det}.`;
      }
      mostrarMensaje(`Decisión "${ETQ[destino] || destino}" registrada y auditada para ${actual.folio}.${sufijoCorreo}`, 'ok');
      if (typeof alCambiarDatos === 'function') alCambiarDatos();
    });
  });

  $('mod-btn-auditoria')?.addEventListener('click', () => ejecutar(cargarAuditoria));

  cargarCatalogoFiltro();
  return {
    cargarCatalogoFiltro,
    refrescarAhora: () => refrescarEnVivo(true),
  };
}
