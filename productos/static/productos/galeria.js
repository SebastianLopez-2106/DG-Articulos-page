const galeria = document.querySelector('[data-galeria]');
const miniaturas = galeria.querySelector('[data-galeria-miniaturas]');

if (miniaturas) {
  const fotos = galeria.querySelector('[data-galeria-fotos]');
  const vistas = fotos.children;
  const botones = miniaturas.querySelectorAll('button');
  const deslizable = window.matchMedia('(width < 48rem), (any-pointer: coarse)');
  let fotoActiva = 0;
  let arrastre;

  function marcarFoto(indice) {
    fotoActiva = indice;
    botones.forEach((boton, posicion) => {
      const activa = posicion === indice;
      boton.setAttribute('aria-pressed', String(activa));
      vistas[posicion].hidden = !deslizable.matches && !activa;
      vistas[posicion].setAttribute('aria-hidden', String(!activa));
    });
  }

  function mostrarFoto(indice) {
    marcarFoto(indice);
    if (deslizable.matches) fotos.scrollLeft = indice * fotos.clientWidth;
  }

  function ajustarGaleria() {
    arrastre = null;
    fotos.classList.remove('galeria-arrastre');
    fotos.classList.toggle('galeria-deslizable', deslizable.matches);
    mostrarFoto(fotoActiva);
  }

  botones.forEach((boton, indice) => {
    boton.addEventListener('click', () => mostrarFoto(indice));
  });

  fotos.addEventListener('scroll', () => {
    if (!deslizable.matches || arrastre || !fotos.clientWidth) return;
    const indice = Math.max(0, Math.min(vistas.length - 1, Math.round(fotos.scrollLeft / fotos.clientWidth)));
    if (indice !== fotoActiva) marcarFoto(indice);
  });

  fotos.addEventListener('pointerdown', (evento) => {
    if (!deslizable.matches || evento.pointerType !== 'mouse' || evento.button !== 0) return;
    evento.preventDefault();
    fotos.setPointerCapture(evento.pointerId);
    arrastre = { id: evento.pointerId, x: evento.clientX, izquierda: fotos.scrollLeft };
    fotos.classList.add('galeria-arrastre');
  });

  fotos.addEventListener('pointermove', (evento) => {
    if (arrastre?.id !== evento.pointerId) return;
    fotos.scrollLeft = arrastre.izquierda + arrastre.x - evento.clientX;
  });

  function terminarArrastre(evento) {
    if (arrastre?.id !== evento.pointerId) return;
    const distancia = arrastre.x - evento.clientX;
    const paso = evento.type === 'pointerup' && Math.abs(distancia) >= 40 ? Math.sign(distancia) : 0;
    const siguiente = Math.max(0, Math.min(vistas.length - 1, fotoActiva + paso));
    arrastre = null;
    fotos.classList.remove('galeria-arrastre');
    mostrarFoto(siguiente);
  }

  fotos.addEventListener('pointerup', terminarArrastre);
  fotos.addEventListener('pointercancel', terminarArrastre);
  fotos.addEventListener('lostpointercapture', terminarArrastre);

  deslizable.addEventListener('change', ajustarGaleria);
  ajustarGaleria();
  miniaturas.hidden = false;
}
