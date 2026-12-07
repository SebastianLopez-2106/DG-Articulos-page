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
let animacionBusqueda;
let entradas;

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

  async function cargarProductos() {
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

      if (primerEnlace && document.activeElement === enlace) primerEnlace.focus();
      if (proximaUrl && proximaUrl !== enlace.href) {
        enlace.href = proximaUrl;
        detectarFinal.observe(enlace);
      } else {
        enlace.hidden = true;
      }
      estado.textContent = '';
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
  detectarFinal.observe(enlace);
}
