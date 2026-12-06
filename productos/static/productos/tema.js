(() => {
  const clave = 'dg-tema';
  const raiz = document.documentElement;

  try {
    const guardado = localStorage.getItem(clave);
    if (guardado === 'claro' || guardado === 'oscuro') {
      raiz.dataset.tema = guardado;
    }
  } catch {
    // El modo claro se mantiene cuando no se puede leer la preferencia.
  }

  document.addEventListener('DOMContentLoaded', () => {
    const boton = document.querySelector('#cambiar-tema');

    function temaActual() {
      return raiz.dataset.tema || 'claro';
    }

    function actualizarBoton() {
      const oscuro = temaActual() === 'oscuro';
      const destino = oscuro ? 'claro' : 'oscuro';
      const nombre = `Cambiar a modo ${destino}`;
      boton.dataset.destino = destino;
      boton.setAttribute('aria-label', nombre);
      boton.title = nombre;
    }

    boton.addEventListener('click', () => {
      const destino = temaActual() === 'oscuro' ? 'claro' : 'oscuro';
      raiz.dataset.tema = destino;
      actualizarBoton();
      try {
        localStorage.setItem(clave, destino);
      } catch {
        // El cambio se aplica en esta página aunque no se pueda guardar.
      }
    });

    actualizarBoton();
    boton.hidden = false;

    const encabezado = document.querySelector('.tienda .encabezado');
    if (encabezado && 'ResizeObserver' in window) {
      const observador = new ResizeObserver(() => {
        raiz.style.setProperty('--alto-encabezado', `${encabezado.offsetHeight}px`);
      });
      observador.observe(encabezado);
    }
  });
})();
