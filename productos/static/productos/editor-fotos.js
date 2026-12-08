function iniciarEncuadre(editor) {
  const archivo = editor.querySelector('input[type="file"]');
  const vista = editor.querySelector('[data-vista-foto]');
  const imagen = vista.querySelector('.foto-imagen');
  const fondo = vista.querySelector('.foto-fondo');
  const controles = editor.querySelector('[data-controles-encuadre]');
  const completa = editor.querySelector('[data-encuadre="completa"]');
  const zoom = editor.querySelector('[data-encuadre="zoom"]');
  const zoomNormal = Number(zoom.dataset.zoomNormal);
  const x = editor.querySelector('[data-encuadre="x"]');
  const y = editor.querySelector('[data-encuadre="y"]');
  const original = imagen.getAttribute('src');
  let url = null;

  function actualizarEncuadre() {
    const nivel = Number(zoom.value);
    vista.classList.toggle('foto-completa', completa.checked || nivel < zoomNormal);
    vista.style.setProperty('--foto-zoom', nivel / zoomNormal);
    vista.style.setProperty('--foto-x', `${x.value}%`);
    vista.style.setProperty('--foto-y', `${y.value}%`);
  }

  function mostrarVista() {
    if (url) URL.revokeObjectURL(url);
    url = archivo.files.length ? URL.createObjectURL(archivo.files[0]) : null;

    const fuente = url || original;
    for (const capa of [imagen, fondo]) {
      if (fuente) capa.src = fuente;
      else capa.removeAttribute('src');
    }
    vista.hidden = !fuente;
    controles.hidden = !fuente;
    actualizarEncuadre();
  }

  controles.addEventListener('input', (evento) => {
    if (evento.target === zoom && Number(zoom.value) < zoomNormal) completa.checked = true;
    actualizarEncuadre();
  });
  completa.addEventListener('change', () => {
    const nivel = Number(zoom.value);
    zoom.value = completa.checked ? Math.min(nivel, 90) : Math.max(nivel, zoomNormal);
    actualizarEncuadre();
  });
  archivo.addEventListener('change', mostrarVista);
  mostrarVista();
}

document.querySelectorAll('[data-editor-foto]').forEach(iniciarEncuadre);

const editorGaleria = document.querySelector('[data-editor-galeria]');
const listaFotos = editorGaleria.querySelector('[data-fotos-lista]');
const plantillaFoto = editorGaleria.querySelector('[data-foto-nueva]');
const contadorFotos = editorGaleria.querySelector('input[name="galeria-TOTAL_FORMS"]');
const selectorFotos = editorGaleria.querySelector('[data-selector-fotos]');
const agregarFotos = editorGaleria.querySelector('[data-agregar-fotos]');

function agregarFila() {
  const indice = Number(contadorFotos.value);
  listaFotos.insertAdjacentHTML('beforeend', plantillaFoto.innerHTML.replaceAll('__prefix__', indice));
  contadorFotos.value = indice + 1;
  const fila = listaFotos.lastElementChild;
  iniciarEncuadre(fila);
  return fila.querySelector('input[type="file"]');
}

agregarFotos.addEventListener('click', () => {
  if (typeof DataTransfer !== 'undefined') selectorFotos.click();
  else agregarFila().focus();
});

selectorFotos.addEventListener('change', () => {
  for (const foto of selectorFotos.files) {
    const disponible = [...listaFotos.children].find((fila) =>
      !fila.querySelector('input[name$="-id"]').value &&
      !fila.querySelector('input[name$="-DELETE"]').checked &&
      !fila.querySelector('input[type="file"]').files.length,
    );
    const campo = disponible ? disponible.querySelector('input[type="file"]') : agregarFila();
    const archivos = new DataTransfer();
    archivos.items.add(foto);
    campo.files = archivos.files;
    campo.dispatchEvent(new Event('change'));
  }
  selectorFotos.value = '';
});

agregarFotos.hidden = false;
