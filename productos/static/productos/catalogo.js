const botonBusqueda = document.querySelector('.abrir-buscador');
const zonaBusqueda = document.querySelector('.encabezado-buscador');
const buscador = zonaBusqueda.querySelector('.buscador');
const campoBusqueda = buscador.querySelector('input[type="search"]');
const controlesEncabezado = botonBusqueda.parentElement.querySelectorAll('.marca, .encabezado-acciones');
const pantallaCompacta = window.matchMedia('(max-width: 30rem)');
const campoEnMismaFila = window.matchMedia('(min-width: 26rem)');
const permiteMovimiento = window.matchMedia('(prefers-reduced-motion: no-preference)');
const cuadricula = document.querySelector('[data-cuadricula-catalogo]');
const enlace = document.querySelector('[data-mas-productos]');
const paginaInicial = Number(cuadricula.dataset.pagina);
let ultimaPagina = paginaInicial;
let prepararPaginacion;
let animacionBusqueda;
let entradas;

cuadricula.addEventListener('click', (evento) => {
  const tarjeta = evento.target.closest('.tarjeta-enlace');
  if (!tarjeta || evento.defaultPrevented || evento.button || evento.ctrlKey || evento.metaKey || evento.shiftKey || evento.altKey) return;

  const regreso = {
    url: location.href,
    pagina: ultimaPagina,
    y: window.scrollY,
    tarjeta: tarjeta.closest('[data-producto]').id,
    textoBusqueda: campoBusqueda.value,
    buscadorAbierto: pantallaCompacta.matches && !zonaBusqueda.hidden,
  };
  // Si el navegador descarta el documento, Django podrá reproducir la primera tanda.
  const url = new URL(location.href);
  if (cuadricula.dataset.mezcla) {
    url.searchParams.set('page', paginaInicial);
    url.searchParams.set('mezcla', cuadricula.dataset.mezcla);
  }
  history.replaceState({ ...history.state, regresoCatalogo: regreso }, '', url);
  history.scrollRestoration = 'manual';
});

function mostrarBuscador(mostrar) {
  zonaBusqueda.hidden = !mostrar;
  botonBusqueda.setAttribute('aria-expanded', String(mostrar));
  botonBusqueda.setAttribute('aria-label', mostrar ? 'Cerrar búsqueda' : 'Buscar');
  const bloquearControles = mostrar && pantallaCompacta.matches && campoEnMismaFila.matches;
  controlesEncabezado.forEach((control) => { control.inert = bloquearControles; });
}

function cancelarAnimacionBusqueda() {
  animacionBusqueda?.cancel();
  animacionBusqueda = null;
  botonBusqueda.removeAttribute('data-cerrando');
}

function ajustarBuscador() {
  const foco = document.activeElement;
  const compacta = pantallaCompacta.matches;
  cancelarAnimacionBusqueda();
  botonBusqueda.hidden = !compacta;
  mostrarBuscador(!compacta || zonaBusqueda.contains(foco));
  if (!compacta && foco === botonBusqueda) campoBusqueda.focus({ preventScroll: true });
}

function cambiarBuscador(abrir) {
  const origen = permiteMovimiento.matches
    ? (zonaBusqueda.hidden ? botonBusqueda : buscador).getBoundingClientRect()
    : null;
  cancelarAnimacionBusqueda();
  mostrarBuscador(abrir);

  if (origen) {
    const destino = (abrir ? zonaBusqueda : botonBusqueda).getBoundingClientRect();
    if (!abrir) mostrarBuscador(true);

    const bordeDerecho = zonaBusqueda.getBoundingClientRect().right;
    const fotograma = (rectangulo) => ({
      width: `${rectangulo.width}px`,
      marginInlineEnd: `${bordeDerecho - rectangulo.right}px`,
    });
    const animacion = buscador.animate([fotograma(origen), fotograma(destino)], {
      duration: 150,
      easing: 'cubic-bezier(0.2, 0.75, 0.3, 1)',
      fill: 'both',
    });
    animacionBusqueda = animacion;
    botonBusqueda.toggleAttribute('data-cerrando', !abrir);
    animacion.onfinish = () => {
      if (animacionBusqueda !== animacion) return;
      if (!abrir) mostrarBuscador(false);
      cancelarAnimacionBusqueda();
    };
  }

  (abrir ? campoBusqueda : botonBusqueda).focus({ preventScroll: true });
}

botonBusqueda.addEventListener('click', () => {
  cambiarBuscador(zonaBusqueda.hidden || botonBusqueda.hasAttribute('data-cerrando'));
});

zonaBusqueda.addEventListener('keydown', (evento) => {
  if (evento.key !== 'Escape' || !pantallaCompacta.matches) return;
  evento.preventDefault();
  cambiarBuscador(false);
});

pantallaCompacta.addEventListener('change', ajustarBuscador);
campoEnMismaFila.addEventListener('change', ajustarBuscador);
ajustarBuscador();

const filtrosCatalogo = document.querySelector('.filtro-catalogo');
if (filtrosCatalogo?.requestSubmit) {
  filtrosCatalogo.addEventListener('change', () => filtrosCatalogo.requestSubmit());
  filtrosCatalogo.querySelector('button[type="submit"]').hidden = true;
}

if (permiteMovimiento.matches && 'IntersectionObserver' in window) {
  entradas = new IntersectionObserver((cambios, instancia) => {
    for (const { isIntersecting, target } of cambios) {
      if (!isIntersecting) continue;
      instancia.unobserve(target);

      if (permiteMovimiento.matches) {
        target.classList.add('tarjeta-entrada');
      }
    }
  }, { threshold: 0.12 });

  document.querySelectorAll('[data-entrada]').forEach((tarjeta) => entradas.observe(tarjeta));
}

if (cuadricula && enlace && 'IntersectionObserver' in window) {
  const estado = document.querySelector('[data-estado-catalogo]');
  const vistos = new Set([...cuadricula.querySelectorAll('[data-producto]')].map(
    (tarjeta) => tarjeta.dataset.producto,
  ));
  let cargando = false;

  const detectarFinal = new IntersectionObserver((cambios) => {
    if (cambios.some((cambio) => cambio.isIntersecting)) cargarProductos();
  }, { rootMargin: '240px 0px' });

  async function cargarProductos(observar = true) {
    if (cargando || enlace.hidden) return;

    cargando = true;
    detectarFinal.unobserve(enlace);
    cuadricula.setAttribute('aria-busy', 'true');
    enlace.setAttribute('aria-disabled', 'true');
    estado.textContent = 'Cargando productos…';

    try {
      const respuesta = await fetch(enlace.href, { headers: { 'X-Catalogo-Parcial': '1' } });
      if (!respuesta.ok) throw new Error('No se pudo cargar la página.');

      const contenido = new DOMParser().parseFromString(await respuesta.text(), 'text/html');
      const tanda = contenido.querySelector('[data-cuadricula-catalogo]');
      if (!tanda) throw new Error('Falta el listado de productos.');

      const siguiente = contenido.querySelector('[data-mas-productos]');
      const proximaUrl = siguiente && new URL(siguiente.getAttribute('href'), enlace.href).href;
      const nuevas = document.createDocumentFragment();
      let primerEnlace;
      for (const tarjeta of tanda.querySelectorAll('[data-producto]')) {
        const id = tarjeta.dataset.producto;
        if (vistos.has(id)) continue;

        vistos.add(id);
        nuevas.append(tarjeta);
        entradas?.observe(tarjeta);
        primerEnlace ||= tarjeta.querySelector('a');
      }
      cuadricula.append(nuevas);
      ultimaPagina = Number(tanda.dataset.pagina);

      if (primerEnlace && document.activeElement === enlace) primerEnlace.focus();
      if (proximaUrl && proximaUrl !== enlace.href) {
        enlace.href = proximaUrl;
        if (observar) detectarFinal.observe(enlace);
      } else {
        enlace.hidden = true;
      }
      estado.textContent = '';
      return true;
    } catch {
      estado.textContent = 'No se pudieron cargar más productos. Usá «Ver más productos» para reintentar.';
    } finally {
      cargando = false;
      cuadricula.removeAttribute('aria-busy');
      enlace.removeAttribute('aria-disabled');
    }
  }

  enlace.addEventListener('click', (evento) => {
    if (evento.button || evento.ctrlKey || evento.metaKey || evento.shiftKey || evento.altKey) return;
    evento.preventDefault();
    cargarProductos();
  });
  prepararPaginacion = async (pagina) => {
    while (ultimaPagina < pagina && !enlace.hidden) {
      if (!await cargarProductos(false)) return;
    }
    if (!enlace.hidden) detectarFinal.observe(enlace);
  };
}

window.addEventListener('pageshow', async (evento) => {
  const desdeHistorial = evento.persisted || performance.getEntriesByType('navigation')[0]?.type === 'back_forward';
  const regreso = desdeHistorial && history.state?.regresoCatalogo;
  if (regreso) {
    campoBusqueda.value = regreso.textoBusqueda;
    if (pantallaCompacta.matches) mostrarBuscador(regreso.buscadorAbierto);
  }
  await prepararPaginacion?.(regreso ? regreso.pagina : paginaInicial);
  if (regreso) {
    document.getElementById(regreso.tarjeta)?.querySelector('a')?.focus({ preventScroll: true });
    window.scrollTo({ top: regreso.y, behavior: 'instant' });
    history.replaceState({ ...history.state, regresoCatalogo: null }, '', regreso.url);
    history.scrollRestoration = 'auto';
  }
});
