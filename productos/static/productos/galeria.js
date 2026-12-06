const galeria = document.querySelector('[data-galeria]');
const miniaturas = galeria.querySelector('[data-galeria-miniaturas]');

if (miniaturas) {
  const vistas = galeria.querySelector('[data-galeria-fotos]').children;
  const botones = miniaturas.querySelectorAll('button');

  function mostrarFoto(indice) {
    botones.forEach((boton, posicion) => {
      boton.setAttribute('aria-pressed', String(posicion === indice));
      vistas[posicion].hidden = posicion !== indice;
    });
  }

  botones.forEach((boton, indice) => {
    boton.addEventListener('click', () => mostrarFoto(indice));
  });
  mostrarFoto(0);
  miniaturas.hidden = false;
}
