# DG Artículos

Catálogo web en Django con un panel privado para gestionar productos, tipos y fotos.

## Probar en Windows

Creá un entorno virtual e instalá las dependencias.

```powershell
py -m venv ss_env
.\ss_env\Scripts\python.exe -m pip install -r requirements.txt
```

Elegí una clave y una ruta privadas para esta instalación. La ruta lleva una barra al final.

```powershell
$env:DJANGO_SECRET_KEY = (.\ss_env\Scripts\python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())")
$env:DJANGO_RUTA_PANEL = ('gestion-dg-' + [guid]::NewGuid().ToString('N') + '/')
.\ss_env\Scripts\python.exe manage.py migrate
.\ss_env\Scripts\python.exe manage.py createsuperuser
.\ss_env\Scripts\python.exe manage.py runserver
```

Abrí el catálogo en <http://127.0.0.1:8000/>. Para entrar al panel, agregá el valor de `DJANGO_RUTA_PANEL` a esa dirección e ingresá con el superusuario.

Para conservar la misma clave y ruta entre sesiones de PowerShell, podés guardarlas como `SECRET_KEY` y `RUTA_PANEL_VENDEDORA` en el archivo local `config/ajustes_locales.py`, que Git ignora.
