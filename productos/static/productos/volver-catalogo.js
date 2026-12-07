const volverCatalogo = document.querySelector('[data-volver-catalogo]');
const referencia = document.referrer ? new URL(document.referrer) : null;
const catalogo = new URL(volverCatalogo.href);

if (catalogo.hash && history.length > 1 && referencia?.origin === catalogo.origin && referencia.pathname === catalogo.pathname) {
  volverCatalogo.addEventListener('click', (evento) => {
    if (evento.button || evento.ctrlKey || evento.metaKey || evento.shiftKey || evento.altKey) return;
    evento.preventDefault();
    history.back();
  });
}
