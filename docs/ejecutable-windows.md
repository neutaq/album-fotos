# Generar el ejecutable de Windows, paso a paso

Esta guía es para quien no ha usado nunca Python ni la terminal. Al final tendrás un fichero `Album_fotos.zip` con el álbum de fotos listo para usar en cualquier PC con Windows, sin instalar nada más y sin conexión a internet.

Solo hay que generarlo **una vez**. Después, el zip se puede copiar a otros ordenadores (por ejemplo, el de tu familia) y allí basta con descomprimirlo.

[← Volver al README](../README.md)

## Antes de empezar

- **Un PC con Windows 10 u 11.** El ejecutable se genera en el mismo sistema en el que se va a usar: desde Linux o Mac no sale un ejecutable de Windows.
- **Conexión a internet**, solo mientras se genera. Se descargan unos cuantos GB: Python, las bibliotecas de inteligencia artificial (la más grande es PyTorch) y los modelos: EmbeddingGemma 2 (1,5 GB), que busca por texto, y AuraFace (261 MB), que reconoce las caras.
- **Unos 10 GB libres en el disco.** El ejecutable acabado ocupa unos 2,5 GB y su zip, unos 1,4 GB; el resto son las descargas y los ficheros de trabajo.
- **Paciencia.** La primera vez puede tardar bastante, según la velocidad de la conexión. Las siguientes van mucho más rápido, porque las descargas se guardan.

No hace falta tener tarjeta gráfica ni saber programar.

## Paso 1 · Instalar uv

[uv](https://docs.astral.sh/uv/) es un programa gratuito que se encarga de todo lo de Python: descarga la versión correcta de Python y las bibliotecas que necesita el proyecto, sin que tengas que instalarlas tú una a una.

1. Abre **PowerShell**: pulsa la tecla Windows, escribe `powershell` y pulsa Intro. Se abre una ventana azul o negra donde se escriben órdenes.
2. Copia esta línea, pégala en la ventana (clic derecho pega) y pulsa Intro:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

   Es el instalador oficial de uv. Cuando termine, dirá que uv se ha instalado.

   Si lo prefieres, también se puede instalar con `winget install --id=astral-sh.uv -e`.

3. **Cierra PowerShell y vuelve a abrirlo.** Hace falta para que Windows encuentre el programa nuevo.
4. Comprueba que funciona escribiendo:

   ```powershell
   uv --version
   ```

   Debe salir `uv` seguido de un número de versión. Si sale «uv no se reconoce como nombre de un cmdlet…», es que no has cerrado y vuelto a abrir PowerShell.

## Paso 2 · Bajar el proyecto

Elige una de las dos opciones. En las dos, el proyecto acaba en `C:\album`. Conviene una carpeta con un nombre corto y en la raíz del disco: Windows a veces falla con rutas muy largas, y así tampoco cae dentro de OneDrive, que intentaría subir a la nube varios GB.

### Opción A · Descargar el ZIP (no hace falta saber nada de git)

1. Abre la página del proyecto en GitHub: <https://github.com/neutaq/album-fotos>.
2. Pulsa el botón verde **Code** y después **Download ZIP**.
3. Ve a la carpeta Descargas, haz clic derecho en `album-fotos-main.zip` y elige **Extraer todo…**.
4. Dentro de lo extraído hay una carpeta `album-fotos-main`. Ábrela hasta ver los ficheros `README.md` y `pyproject.toml`, y la carpeta `scripts`. **Esa** es la carpeta del proyecto (a veces Windows la mete dentro de otra con el mismo nombre).
5. Mueve esa carpeta a `C:\` y cámbiale el nombre a `album`. Al final, el fichero `C:\album\pyproject.toml` debe existir.

### Opción B · Con git

Si tienes [git](https://git-scm.com/download/win) instalado, en PowerShell:

```powershell
git clone https://github.com/neutaq/album-fotos.git C:\album
```

Con git, más adelante podrás traer los cambios nuevos del proyecto con `git pull` (dentro de `C:\album`) en vez de volver a descargarlo todo.

## Paso 3 · Abrir PowerShell en la carpeta del proyecto

La orden del paso siguiente hay que darla **dentro** de la carpeta del proyecto. En PowerShell escribe:

```powershell
cd C:\album
```

Otra forma: abre `C:\album` en el Explorador de archivos, haz clic en la barra de direcciones (donde pone la ruta), escribe `powershell` y pulsa Intro. Se abre PowerShell ya situado en esa carpeta.

En los dos casos, la línea de PowerShell empieza ahora por `PS C:\album>`.

## Paso 4 · Generar el ejecutable

Escribe esta orden y pulsa Intro:

```powershell
uv run --group exe scripts/build_exe.py
```

Qué hace, por orden:

1. uv descarga **Python 3.13** si no lo tienes (no toca ningún otro Python que haya en el PC).
2. uv crea la carpeta `C:\album\.venv` e instala ahí **las bibliotecas** del proyecto, en las versiones exactas con las que se ha probado, más **PyInstaller**, el programa que fabrica el ejecutable (eso es lo que añade `--group exe`).
3. El script descarga **los modelos**: EmbeddingGemma 2 (1,5 GB) y AuraFace (261 MB), siempre la misma versión. YuNet, el que encuentra las caras, ya viene con el proyecto.
4. PyInstaller junta Python, las bibliotecas, la web y los modelos en una carpeta con el ejecutable.
5. El script **prueba el ejecutable** (carga los modelos, hace una búsqueda de prueba y agrupa dos caras) y, si va bien, lo comprime en un zip.

Mientras trabaja, salen muchas líneas de texto. Es normal, y también lo son algunos avisos que pueden aparecer, como:

- `Failed to hardlink files; falling back to full copy` (uv copia los ficheros en vez de enlazarlos; solo tarda un poco más);
- avisos que mencionan `tensorboard` o `DeprecationWarning` (son de las bibliotecas y no afectan).

**No cierres la ventana** hasta que acabe. Sabrás que ha terminado bien porque, al final, dice:

```
Comprobando el ejecutable…
Comprobación correcta: modelo en cpu, sqlite-vec, búsqueda (0.723), caras (512 números) y grupos (1)
Comprimiendo (unos minutos)…

Hecho: C:\album\dist\Album_fotos (2,5 GB) y C:\album\dist\Album_fotos.zip
```

## Paso 5 · Probarlo y repartirlo

En `C:\album\dist` tienes:

- `Album_fotos.zip`: lo que se copia a otros ordenadores (un pendrive, un disco externo…);
- `Album_fotos`: la misma carpeta sin comprimir, para probarla aquí mismo.

Para usarlo en cualquier PC:

1. Descomprime el zip en una carpeta en la que se pueda escribir, por ejemplo **Documentos** (no en «Archivos de programa»).
2. Copia tus fotos dentro de la carpeta `fotos` (puedes usar subcarpetas).
3. Haz doble clic en `Album_fotos.exe`. Se abre una ventana negra y, al poco, el navegador con el álbum.
4. La primera vez, pulsa **Actualizar fotos** para que lea todas las fotos y, después, busque las caras. Con muchas fotos tarda un rato, porque va solo con el procesador: entre 15 y 25 minutos por cada 1.000 fotos. Mientras busca las caras ya se puede usar el álbum.
5. Para poner nombres, pulsa **Poner nombres** en el panel de la izquierda.
6. Para apagarlo, cierra la ventana negra.

La carpeta trae un `LEEME.txt` que explica esto mismo a quien lo vaya a usar, incluido el aviso azul «Windows protegió su PC» que sale la primera vez (el programa no está firmado): se pulsa **Más información** y después **Ejecutar de todas formas**.

Las caras y los nombres se guardan en la carpeta `data`, junto al ejecutable. Son datos de la familia: si repartes el álbum ya usado, comparte el zip original, nunca la carpeta `data`.

## Si algo sale mal

| Qué ves | Qué hacer |
|---|---|
| `uv no se reconoce como nombre de un cmdlet…` | Cierra PowerShell y vuelve a abrirlo después de instalar uv. Si sigue, reinicia el PC. |
| `No such file or directory` o `can't open file … build_exe.py` | No estás en la carpeta del proyecto. Escribe `cd C:\album` y comprueba que existe `C:\album\pyproject.toml`. |
| Se corta la descarga o falla por la conexión | Vuelve a ejecutar la misma orden: lo ya descargado se aprovecha. |
| `No space left on device` o un error de espacio | Libera espacio en el disco (hacen falta unos 10 GB) y vuelve a ejecutarla. |
| El antivirus avisa o va muy lento | Es habitual con ejecutables recién creados que no están firmados. Puedes dejarlo terminar o añadir `C:\album` a sus excepciones. |
| Al abrir el álbum: «esta carpeta no deja guardar archivos» | Lo has puesto en una carpeta protegida, como «Archivos de programa». Mueve la carpeta del álbum entera a **Documentos** o al **Escritorio** y vuelve a abrirlo. |
| Otro error | Guarda todo lo que sale en un fichero para poder consultarlo: `uv run --group exe scripts/build_exe.py *> C:\album\error.txt` |

## Para volver a generarlo

Si el proyecto cambia (por ejemplo, después de un `git pull` o de descargar el ZIP otra vez), basta con repetir los pasos 3 y 4. Ya no se descarga nada que no haya cambiado, así que va mucho más rápido. La carpeta `dist` se sustituye por la nueva.

[← Volver al README](../README.md)
