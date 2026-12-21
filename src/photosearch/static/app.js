const $ = (selector) => document.querySelector(selector);
const grid = $("#grid");
const query = $("#query");
const status = $("#status");
const chip = $("#chip");
const viewer = $("#viewer");
const filter = $("#filter");
const threshold = $("#threshold");

let shown = []; // fotos de la rejilla, en orden: el visor pasa de una a otra
let total = 0; // fotos de la lista entera: en las recientes, también las que aún no han llegado
let nextPage = null; // en las recientes, trae del servidor las siguientes; en lo demás ya está todo
let found = { results: [], ms: 0, label: "" }; // la búsqueda entera, antes de aplicar el parecido mínimo
let current = 0; // posición en shown de la foto abierta en el visor
let currentFolder = null; // <summary> de la carpeta elegida en el árbol
let lastRequest = 0; // para descartar respuestas de búsquedas que ya no importan
let painted = 0; // fotos ya pintadas en la rejilla (con los títulos de mes, grid.children no las cuenta)
let byDate = false; // las recientes y las carpetas van por fecha: se agrupan por meses
let tokens = 70; // tokens por imagen del índice en el que se busca: en el modo normal, siempre el de partida
let chosenTokens = 70; // la opción elegida en el modo avanzado (se recuerda aunque estés en el normal)
let advanced = false; // modo avanzado: tokens, puntuaciones y parecido mínimo. La web arranca siempre en el normal
let within = null; // {params, label, show}: las personas entre cuyas fotos se busca. Lo pone people.js
let again = null; // repite la búsqueda en curso: al cambiar de tokens, los resultados cambian

const PAGE = 60; // recientes que se piden al servidor cada vez
const ALL = 4096; // en las búsquedas se piden todas: ordenarlas cuesta lo mismo que ordenar 30
const CHUNK = 60; // tarjetas que se pintan cada vez que te acercas al final de la rejilla
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

async function load(url, options, describe, pages = null, dated = false) {
  const request = ++lastRequest;
  const response = await fetch(url, options);
  const data = await response.json();
  if (request !== lastRequest) return null;
  if (!response.ok) { // p. ej., un fichero que no es una foto: se dice por qué y la rejilla se queda como estaba
    status.textContent = data.detail ?? "No se ha podido buscar";
    return null;
  }
  nextPage = pages;
  render(data.results, data.total, dated);
  status.textContent = describe(data);
  enableFilter(false); // solo lo activa loadSearch
  return data;
}

// Sin búsqueda no hay puntuaciones que filtrar: el deslizador sigue a la vista, pero en gris
function enableFilter(on) {
  threshold.disabled = !on;
  filter.classList.toggle("off", !on);
  filter.title = on ? "" : "Busca algo (o pulsa «Más como esta») para filtrar por parecido";
  if (on) return;
  threshold.value = threshold.min; // a la izquierda: sin filtro
  $("#threshold-value").textContent = "–";
}

// Trae la siguiente página de recientes y la añade a shown. Si ya se está pidiendo, espera a esa
let fetching = null;
function grow() {
  if (!fetching) {
    const request = lastRequest;
    fetching = nextPage(shown.length)
      .then((results) => {
        if (request === lastRequest) shown.push(...results); // si mientras tanto se pidió otra cosa, se tira
      })
      .finally(() => (fetching = null));
  }
  return fetching;
}
const hasMore = () => shown.length < total;

// Una búsqueda trae todas las fotos, ordenadas; el deslizador decide hasta qué parecido se ven
async function loadSearch(url, options, label) {
  const data = await load(url, options, () => "");
  if (!data) return; // respuesta descartada: ya se pidió otra cosa
  found = { ...data, label: label + (within?.label ?? "") };
  const scores = data.results.map((photo) => photo.score);
  threshold.max = scores[0] ?? 1; // la más parecida va primero
  threshold.min = Math.floor((scores.at(-1) ?? 0) * 100) / 100;
  threshold.value = threshold.min; // al empezar, todas: eres tú quien decide dónde cortar
  enableFilter(scores.length > 0);
  applyThreshold();
}

function applyThreshold() {
  const min = Number(threshold.value);
  const visible = found.results.filter((photo) => photo.score >= min);
  render(visible);
  $("#threshold-value").textContent = min.toLocaleString("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const of = visible.length < found.results.length ? ` de ${found.results.length}` : "";
  status.textContent = `${plural(visible.length, "foto")}${of}${found.label} · ${found.ms} ms${indexNote()}`;
}
threshold.addEventListener("input", applyThreshold); // filtra en el navegador, sin volver a buscar

function render(results, all = results.length, dated = false) {
  shown = results;
  total = all;
  byDate = dated;
  painted = 0;
  grid.replaceChildren();
  paintMore();
  watchEnd();
}

// La rejilla es una lista de grupos: uno por mes si van por fecha y uno solo si no
const monthOf = (photo) =>
  photo.taken_at ? new Date(photo.taken_at).toLocaleDateString("es-ES", { month: "long", year: "numeric" }) : "Sin fecha";

function paintMore() {
  for (const photo of shown.slice(painted, painted + CHUNK)) {
    const month = byDate ? monthOf(photo) : "";
    let group = grid.lastElementChild;
    if (!group || group.dataset.month !== month) { // empieza otro mes: grupo nuevo, con su título
      group = document.createElement("section");
      group.className = "group";
      group.dataset.month = month;
      group.innerHTML = month ? `<h2 class="month">${month}</h2><div class="photos"></div>` : `<div class="photos"></div>`;
      grid.append(group);
    }
    group.lastElementChild.append(card(photo, painted++));
  }
}

function card(photo, index) {
  const button = document.createElement("button");
  button.className = "card";
  button.style.setProperty("--r", photo.ratio || 4 / 3); // ancho / alto: decide cuánto ocupa en su fila
  if (photo.taken_at) {
    button.dataset.date = new Date(photo.taken_at).toLocaleDateString("es-ES", { dateStyle: "medium" });
  }
  button.innerHTML = `<img src="${photo.thumb}" loading="lazy" alt="">`;
  button.firstChild.onload = button.firstChild.onerror = () => button.classList.add("loaded"); // fin del esqueleto
  if (photo.score !== undefined) {
    button.insertAdjacentHTML("beforeend", `<span class="score">${photo.score.toFixed(2)}</span>`);
  }
  button.onclick = () => openViewer(index);
  button.ondragstart = () => (dragged = photo); // arrastrarla al buscador (o a cualquier sitio): parecidas a esta
  button.ondragend = () => (dragged = null);
  return button;
}

// Desplazamiento infinito: #sentinel está bajo la rejilla y, al acercarse a la pantalla, se pinta otro trozo
const sentinel = $("#sentinel");
const pager = new IntersectionObserver(async (entries) => {
  if (!entries[0].isIntersecting) return;
  if (painted >= shown.length) { // todo lo que hay ya está pintado
    if (!hasMore() || !nextPage) return;
    await grow(); // en las recientes, se piden más al servidor
  }
  paintMore();
  watchEnd();
}, { rootMargin: "800px" }); // 800 px antes de llegar: al bajar no se ve el hueco

function watchEnd() {
  pager.unobserve(sentinel); // y se vuelve a observar: si aún está a la vista, el aviso llega otra vez
  pager.observe(sentinel);
}

function setChip(src) {
  chip.hidden = !src;
  if (src) chip.querySelector("img").src = src;
}

function showLatest() {
  again = null;
  setChip(null);
  selectFolder(null);
  allPhotos.classList.add("current");
  const url = (offset) => `/api/photos?limit=${PAGE}&offset=${offset}`;
  const more = (offset) => fetch(url(offset)).then((response) => response.json()).then((data) => data.results);
  return load(url(0), {}, (d) => `${plural(d.total, "foto")} recientes`, more, true);
}

function searchText(text) {
  setChip(null);
  selectFolder(null, true);
  if (!text.trim()) return within ? within.show() : showLatest();
  again = () => searchText(text);
  loadSearch(`/api/search?q=${encodeURIComponent(text)}&k=${ALL}&tokens=${tokens}${within?.params ?? ""}`, {}, "");
}

function searchSimilar(photo) {
  query.value = "";
  setChip(photo.thumb);
  selectFolder(null, true);
  again = () => searchSimilar(photo);
  loadSearch(`/api/similar/${photo.id}?k=${ALL}&tokens=${tokens}${within?.params ?? ""}`, {}, " parecidas");
}

function searchByImage(file) {
  query.value = "";
  setChip(URL.createObjectURL(file));
  selectFolder(null, true);
  again = () => searchByImage(file);
  const body = new FormData();
  body.append("file", file);
  loadSearch(`/api/search-by-image?k=${ALL}&tokens=${tokens}${within?.params ?? ""}`, { method: "POST", body }, " parecidas");
}

// Búsqueda mientras escribes, con un pequeño margen entre teclas
let typingTimer;
query.addEventListener("input", () => {
  clearTimeout(typingTimer);
  typingTimer = setTimeout(() => searchText(query.value), 200);
});
$("#search").addEventListener("submit", (event) => {
  event.preventDefault();
  searchText(query.value);
});
chip.querySelector("button").onclick = () => {
  within ? within.show() : showLatest();
  query.focus();
};

// Visor a pantalla completa
const original = (photo) => `/api/photos/${photo.id}/original`;

function showPhoto(index) {
  current = index;
  const photo = shown[index];
  resetZoom(); // cada foto empieza ajustada a la ventana
  photoImg.src = original(photo);
  viewer.dispatchEvent(new CustomEvent("photo", { detail: photo }));
  $("#viewer-date").textContent = photo.taken_at
    ? new Date(photo.taken_at).toLocaleDateString("es-ES", { dateStyle: "long" })
    : "";
  $("#viewer-count").textContent = `${index + 1} / ${total}`;
  $("#prev").disabled = index === 0; // sin dar la vuelta: en los extremos la flecha desaparece
  $("#next").disabled = index === total - 1;
  for (const near of [shown[index - 1], shown[index + 1]]) {
    if (near) new Image().src = original(near); // precarga: el paso a la vecina es instantáneo
  }
}

async function step(delta) {
  const index = current + delta;
  if (index === shown.length && hasMore() && nextPage) await grow(); // la siguiente aún no ha llegado
  if (index >= 0 && index < shown.length) showPhoto(index);
}

function openViewer(index) {
  showPhoto(index);
  viewer.showModal(); // Escape lo cierra sin código: es lo que hace un <dialog> modal
}
$("#prev").onclick = () => step(-1);
$("#next").onclick = () => step(1);
$("#more").onclick = () => {
  viewer.close();
  searchSimilar(shown[current]);
};
$("#close").onclick = () => viewer.close();
viewer.addEventListener("click", (event) => {
  if (gesture?.moved) return (gesture = null); // se estaba arrastrando, no era un clic
  if (event.target === viewer || event.target === stage) viewer.close(); // clic en el fondo, fuera de la foto
});
document.addEventListener("keydown", (event) => { // en document: funciona tenga el foco quien lo tenga
  if (!viewer.open || $(".ask[open]") || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
  event.preventDefault();
  step(event.key === "ArrowLeft" ? -1 : 1);
});
let lastWheel = 0;
let lastDirection = 0;
viewer.addEventListener("wheel", (event) => {
  event.preventDefault(); // que la página de detrás no se desplace, ni se amplíe con Ctrl
  if (event.ctrlKey) { // Ctrl + rueda, y también el pellizco en el touchpad, que llega así
    const dy = event.deltaMode === 1 ? event.deltaY * 16 : event.deltaY; // Firefox a veces cuenta en líneas
    zoomTo(zoom.s * Math.exp(-Math.max(-50, Math.min(50, dy)) / 100), event.clientX, event.clientY);
    return;
  }
  if (zoom.s > 1) return panBy(-event.deltaX, -event.deltaY); // con zoom, la rueda mueve la foto
  const delta = Math.abs(event.deltaX) > Math.abs(event.deltaY) ? event.deltaX : event.deltaY;
  const direction = Math.sign(delta);
  const newGesture = event.timeStamp - lastWheel > 200 || direction !== lastDirection; // un touchpad lanza decenas de eventos seguidos
  lastWheel = event.timeStamp;
  lastDirection = direction;
  if (direction && newGesture) step(direction); // un paso por gesto, no por evento
}, { passive: false });

// Zoom: la foto ya es la original, así que basta con ampliarla con transform
const stage = $("#stage");
const photoImg = $("#viewer-img");
const MAX_ZOOM = 8;
let zoom = { s: 1, x: 0, y: 0 }; // escala y desplazamiento en píxeles

function applyZoom() {
  photoImg.style.transform = `translate(${zoom.x}px, ${zoom.y}px) scale(${zoom.s})`;
  viewer.classList.toggle("zoomed", zoom.s > 1);
  stage.dispatchEvent(new Event("zoom")); // los recuadros de las caras siguen a la foto
}

function resetZoom() {
  zoom = { s: 1, x: 0, y: 0 };
  applyZoom();
}

// Dónde está la foto sin zoom, medido desde la esquina del escenario
function layout() {
  const room = stage.getBoundingClientRect();
  const box = photoImg.getBoundingClientRect(); // ya ampliada: se deshace el zoom
  return {
    room,
    left: box.left - room.left - zoom.x,
    top: box.top - room.top - zoom.y,
    width: box.width / zoom.s,
    height: box.height / zoom.s,
  };
}

// Si la foto no cabe, sus bordes no pueden entrar en el escenario; si cabe, va centrada
function limit(offset, start, size, room) {
  const scaled = size * zoom.s;
  if (scaled <= room) return (room - scaled) / 2 - start;
  return Math.min(-start, Math.max(room - scaled - start, offset));
}

function panBy(dx, dy, box = layout()) {
  zoom.x = limit(zoom.x + dx, box.left, box.width, box.room.width);
  zoom.y = limit(zoom.y + dy, box.top, box.height, box.room.height);
  applyZoom();
}

function zoomTo(scale, clientX, clientY) {
  const box = layout();
  const s = Math.min(MAX_ZOOM, Math.max(1, scale));
  const cx = clientX - box.room.left - box.left; // el punto señalado, desde la esquina de la foto sin zoom
  const cy = clientY - box.room.top - box.top;
  zoom.x = cx - ((cx - zoom.x) * s) / zoom.s; // ese punto se queda quieto mientras la foto crece
  zoom.y = cy - ((cy - zoom.y) * s) / zoom.s;
  zoom.s = s;
  panBy(0, 0, box);
}

function toggleZoom(clientX, clientY) {
  if (zoom.s > 1) return resetZoom();
  const real = photoImg.naturalWidth / layout().width; // la escala en la que un píxel de la foto es un píxel de pantalla
  zoomTo(Math.max(2, real), clientX, clientY);
}

// Gestos con el ratón o los dedos: arrastrar, deslizar, pellizcar y doble toque
const pointers = new Map(); // los dedos (o el ratón) apoyados: id → última posición
let gesture = null; // el gesto en curso: dónde empezó y qué ha pasado
let lastTap = 0;
const distance = ([a, b]) => Math.hypot(a.x - b.x, a.y - b.y);
const middle = ([a, b]) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });

stage.addEventListener("pointerdown", (event) => {
  if (event.button !== 0) return; // solo el botón principal
  pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
  if (pointers.size === 1) {
    gesture = { x: event.clientX, y: event.clientY, onPhoto: event.target === photoImg, moved: false, pinched: false };
  } else {
    gesture.pinched = true; // un segundo dedo: ya no es deslizar ni tocar
  }
});

stage.addEventListener("pointermove", (event) => {
  const last = pointers.get(event.pointerId);
  if (!last) return; // el ratón pasa por encima sin pulsar
  const now = { x: event.clientX, y: event.clientY };
  if (pointers.size === 2) {
    const before = [...pointers.values()];
    const after = before.map((p) => (p === last ? now : p));
    const [from, to] = [middle(before), middle(after)];
    zoomTo((zoom.s * distance(after)) / distance(before), from.x, from.y); // separar los dedos amplía
    panBy(to.x - from.x, to.y - from.y); // y moverlos a la vez desplaza
  } else if (zoom.s > 1) {
    panBy(now.x - last.x, now.y - last.y);
  }
  pointers.set(event.pointerId, now);
  if (!gesture.moved && Math.hypot(now.x - gesture.x, now.y - gesture.y) > 8) {
    gesture.moved = true;
    stage.setPointerCapture(event.pointerId); // seguir el gesto aunque salga del escenario
  }
});

stage.addEventListener("pointerup", (event) => {
  if (!pointers.delete(event.pointerId) || pointers.size) return; // aún queda un dedo apoyado
  const dx = event.clientX - gesture.x;
  const dy = event.clientY - gesture.y;
  if (!gesture.moved && gesture.onPhoto) {
    if (event.timeStamp - lastTap < 300) { // dos toques seguidos: doble clic con ratón o con dedo
      toggleZoom(event.clientX, event.clientY);
      lastTap = 0;
    } else {
      lastTap = event.timeStamp;
    }
  } else if (!gesture.pinched && zoom.s === 1 && Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy)) {
    step(dx < 0 ? 1 : -1); // deslizar hacia la izquierda trae la siguiente, como pasar página
  }
});

stage.addEventListener("pointercancel", (event) => pointers.delete(event.pointerId));

// Arrastrar una foto: un fichero desde el ordenador o una miniatura de la propia rejilla
const drop = $("#drop");
let dragged = null; // la foto de la rejilla que se está arrastrando, si es de aquí
addEventListener("dragover", (event) => {
  event.preventDefault();
  drop.classList.add("on");
});
addEventListener("dragleave", (event) => {
  if (!event.relatedTarget) drop.classList.remove("on");
});
addEventListener("drop", (event) => {
  event.preventDefault();
  drop.classList.remove("on");
  if (dragged) return searchSimilar(dragged); // ya está indexada: como «Más como esta», sin pasar por el modelo
  const file = event.dataTransfer.files[0];
  if (file && (file.type.startsWith("image/") || /\.hei[cf]$/i.test(file.name))) return searchByImage(file); // HEIC: a veces llega sin tipo
  status.textContent = file
    ? "Eso no es una foto"
    : "Arrastra una foto desde tu ordenador o desde esta página; de otras webs llega solo un enlace";
});

// Árbol de carpetas: un <details> por carpeta, que el navegador abre y cierra sin JavaScript
const tree = $("#tree");
const allPhotos = $("#all");

function selectFolder(summary, searching = false) { // la llaman todas las vistas de fotos, y people.js se entera aquí
  document.dispatchEvent(new CustomEvent("photos-view", { detail: { searching } })); // al buscar, las personas elegidas se quedan
  allPhotos.classList.remove("current");
  currentFolder?.classList.remove("current");
  currentFolder = summary;
  summary?.classList.add("current");
}

function showFolder(folder, summary) {
  query.value = "";
  setChip(null);
  selectFolder(summary);
  closeDrawer();
  again = null; // las carpetas no dependen de los tokens
  const url = `/api/photos?folder=${encodeURIComponent(folder.path)}`;
  load(url, {}, (d) => `${plural(d.results.length, "foto")} en ${folder.name}`, null, true);
}

function folderNode(folder, open) {
  const details = document.createElement("details");
  const summary = document.createElement("summary");
  summary.innerHTML = '<svg class="chev"><use href="#i-right"/></svg><svg><use href="#i-folder"/></svg><span></span><small></small>';
  summary.querySelector("span").textContent = folder.name; // textContent: el nombre no se lee como HTML
  summary.querySelector("small").textContent = folder.count || "";
  summary.title = folder.path; // la ruta entera, al pasar el ratón
  summary.onclick = (event) => {
    if (summary === currentFolder) return; // ya elegida: el clic solo la abre o la cierra
    if (details.open) event.preventDefault(); // elegir una carpeta abierta no la cierra
    showFolder(folder, summary);
  };
  details.open = open;
  details.classList.toggle("leaf", !folder.children.length);
  details.append(summary, ...folder.children.map((child) => folderNode(child, false))); // recursiva: cada hija, con las suyas
  return details;
}

allPhotos.onclick = () => {
  query.value = "";
  closeDrawer();
  showLatest();
};

// El botón ☰: en el PC esconde o enseña el árbol; en el móvil lo abre como panel lateral
const mobile = matchMedia("(max-width: 760px)");
const closeDrawer = () => document.body.classList.remove("drawer");
$("#menu").onclick = () => document.body.classList.toggle(mobile.matches ? "drawer" : "hide-side");
$("#scrim").onclick = closeDrawer;

async function loadTree() {
  const root = await fetch("/api/folders").then((response) => response.json());
  currentFolder = null; // el árbol se rehace entero: la carpeta marcada ya no está en él
  tree.replaceChildren(folderNode(root, true));
}

// Actualizar fotos: el servidor indexa en segundo plano y aquí se pregunta cada medio segundo cómo va
const refresh = $("#refresh");
const job = $("#job");
const progress = $("#progress");
const stopButton = $("#job-stop");
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const refreshState = () => fetch("/api/refresh").then((response) => response.json());
let working = false; // hay una actualización o un cálculo en marcha

// Un rato, dicho como lo diría una persona
function duration(seconds) {
  const minutes = Math.round(seconds / 60);
  if (minutes <= 1) return "un minuto o menos";
  if (minutes < 90) return `unos ${minutes} minutos`;
  return `unas ${Math.round(minutes / 60)} horas`;
}

// Cuánto falta, a partir de lo que se lleva: tras unos segundos, el ritmo ya es fiable
function remaining(done, total, since) {
  const seconds = (performance.now() - since) / 1000;
  if (!done || seconds < 5) return "";
  return ` · tiempo restante: ${duration(((total - done) * seconds) / done)}`;
}

async function followRefresh() {
  working = true;
  refresh.disabled = true;
  stopButton.disabled = false;
  job.hidden = false;
  let since = null;
  const summary = ({ added, removed, moved, total }) =>
    [plural(added, "nueva"), plural(removed, "quitada"), ...(moved ? [plural(moved, "movida")] : []), plural(total, "foto")].join(" · ");
  const showChanges = () => {
    if (document.body.classList.contains("naming")) return loadTree(); // poniendo nombres: no se le quita de delante
    query.value = "";
    return Promise.all([showLatest(), loadTree()]);
  };
  try {
    let data = await refreshState();
    let faces = data.phase === "faces"; // ya estaba buscando caras al abrir la página
    const computing = data.computing; // un índice nuevo, o null si solo se ponen al día los que hay
    $("#job-title").textContent = computing ? `Calculando el índice de ${computing} tokens` : "Actualizando fotos";
    let told = false;
    while (data.running) {
      if (data.phase === "faces" && !faces) {
        faces = true;
        since = null; // otra cuenta: el ritmo de las caras no es el de los vectores
        await Promise.all([showChanges(), loadTokens()]); // las fotos ya están al día: se enseñan sin esperar a las caras
        status.textContent = summary(data.result);
      }
      if (faces) $("#job-title").textContent = "Buscando caras";
      if (faces && !told) {
        told = true;
        document.dispatchEvent(new Event("scanning")); // people.js: avisa en «¿Quién es?»
      }
      if (faces) $("#job-device").textContent = "Con el procesador, en segundo plano: puedes seguir usando el álbum";
      else if (tokenInfo.device) $("#job-device").textContent = `Con ${deviceText()}`; // puede llegar después de empezar
      if (computing) tokenLabel(computing).textContent = "calculando…";
      if (data.stopping) {
        stopButton.disabled = true;
        $("#job-text").textContent = "Deteniendo: termina lo que tiene a medias…";
      } else if (data.total) {
        since ??= performance.now() - 1; // desde el primer avance: así no cuenta el tiempo de buscar cambios
        progress.max = data.total;
        progress.value = data.done;
        const unit = computing || faces ? " fotos" : ""; // al actualizar cuenta vectores: cada foto nueva, uno por índice
        $("#job-text").textContent = `${number(data.done)} de ${number(data.total)}${unit}${remaining(data.done, data.total, since)}`;
      } else {
        progress.removeAttribute("value"); // sin valor, la barra no indica cuánto falta
        $("#job-text").textContent = faces ? "Preparando… (la primera vez se descarga el modelo, 260 MB)" : "Buscando cambios…";
      }
      await wait(500);
      data = await refreshState();
    }
    await loadTokens(); // cuántas fotos tiene ahora cada índice (también si ha fallado: puede haberse quedado a medias)
    if (data.error) {
      status.textContent = data.error;
      return;
    }
    const { total, stopped } = data.result;
    const changes = summary(data.result);
    if (computing && !stopped) {
      setTokens(computing); // el índice recién calculado pasa a ser el elegido
      if (advanced && again) return again(); // con la búsqueda que había (en el normal se sigue buscando en el de partida)
      status.textContent = `Índice de ${computing} tokens calculado · ${plural(total, "foto")}`;
    } else if (computing) {
      status.textContent = `Cálculo del índice de ${computing} tokens detenido: no se ha guardado`;
    } else if (data.result.faces_error) {
      status.textContent = `${changes} · No se han podido buscar las caras: ${data.result.faces_error}`;
    } else {
      if (!faces) await showChanges(); // si ha habido caras, ya se enseñaron: no se toca lo que se esté mirando
      const found = data.result.faces;
      if (stopped) status.textContent = `Actualización detenida · ${changes}`;
      else if (found?.stopped) status.textContent = "Búsqueda de caras detenida: seguirá donde estaba al volver a actualizar";
      else status.textContent = found ? `${changes} · ${plural(found.total, "cara")}` : changes;
    }
  } catch {
    status.textContent = "No se ha podido actualizar";
  } finally {
    working = false;
    document.dispatchEvent(new Event("updated")); // people.js: puede haber caras nuevas
    refresh.disabled = false;
    job.hidden = true;
  }
}

// Sin tokens, pone al día los índices ya calculados (en el modo normal, solo el de partida); con tokens, además calcula ese
async function startRefresh(computing = null) {
  const url = computing ? `/api/refresh?tokens=${computing}` : `/api/refresh${advanced ? "" : "?all_indexes=false"}`;
  const response = await fetch(url, { method: "POST" }).catch(() => null);
  if (response?.ok || response?.status === 409) return followRefresh(); // 409: ya había una en marcha y se sigue esa
  status.textContent = "No se ha podido actualizar";
}
refresh.onclick = () => startRefresh();

// «Detener»: el servidor para tras la foto en curso; followRefresh() se entera en su siguiente consulta
stopButton.onclick = () => {
  stopButton.disabled = true;
  fetch("/api/refresh/stop", { method: "POST" }).catch(() => null);
};

// Preferencias de quien mira: se guardan en el navegador. Si no se puede (modo privado), se olvidan al cerrar
function remember(key, value) {
  try {
    value ? localStorage.setItem(key, value) : localStorage.removeItem(key);
  } catch {}
}
const recall = (key) => {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
};

const scores = $("#scores");
function showScores(on) {
  scores.setAttribute("aria-pressed", on);
  document.body.classList.toggle("show-scores", on);
  remember("scores", on ? "1" : null);
}
scores.onclick = () => showScores(scores.getAttribute("aria-pressed") !== "true");
showScores(recall("scores") === "1");

// Tema: Claro, Oscuro o Auto (""), que sigue al sistema. El <script> de index.html ya lo aplicó al cargar
const themes = document.querySelectorAll("#theme button");
function setTheme(theme) {
  document.documentElement.dataset.theme = theme; // style.css cambia los colores según este atributo
  for (const button of themes) button.setAttribute("aria-checked", button.dataset.value === theme);
  remember("theme", theme);
}
for (const button of themes) button.onclick = () => setTheme(button.dataset.value);
setTheme(document.documentElement.dataset.theme || "");

// Tokens por imagen: cada opción tiene su índice. Uno sin calcular se calcula al elegirlo, si se confirma
const tokenButtons = document.querySelectorAll("#tokens button");
const compute = $("#compute");
let tokenInfo = { options: [], total: 0, default: 70, device: null, device_name: null }; // lo rellena loadTokens()
const option = (value) => tokenInfo.options.find((o) => o.tokens === value);
const number = (n) => n.toLocaleString("es-ES", { maximumFractionDigits: 1 });
const tokenLabel = (value) => $(`#tokens [data-value="${value}"] small`);

async function loadTokens() {
  tokenInfo = await fetch("/api/tokens").then((response) => response.json());
  for (const button of tokenButtons) {
    const { tokens: value, computed, photos, per_second } = option(Number(button.dataset.value));
    const count = photos < tokenInfo.total ? `${number(photos)} de ${number(tokenInfo.total)}` : number(photos);
    const speed = per_second ? ` · ${number(per_second)} fotos/s` : "";
    button.querySelector("small").textContent = computed ? `${count} fotos${speed}` : "sin calcular";
    button.title = `${value} tokens por imagen: ${computed ? `${count} fotos${speed}` : "sin calcular"}`; // también con los botones estrechos
  }
}

// Con qué se calculan los vectores: sin tarjeta gráfica, todo va muchísimo más lento
function deviceText() {
  if (tokenInfo.device === "cuda") return `la tarjeta gráfica${tokenInfo.device_name ? ` (${tokenInfo.device_name})` : ""}`;
  if (tokenInfo.device === "mps") return "la tarjeta gráfica del Mac";
  return "el procesador";
}

// En el estado de una búsqueda: avisa si el índice aún no tiene todas las fotos
function indexNote() {
  const photos = option(tokens)?.photos ?? tokenInfo.total;
  return photos < tokenInfo.total ? ` · el índice de ${tokens} tokens tiene ${number(photos)} de ${number(tokenInfo.total)} fotos` : "";
}

function setTokens(value) {
  chosenTokens = value;
  tokens = advanced ? value : tokenInfo.default;
  for (const button of tokenButtons) button.setAttribute("aria-checked", Number(button.dataset.value) === value);
  remember("tokens", value === tokenInfo.default ? null : String(value));
}

// Segundos que tardará, con la velocidad medida en este ordenador o, si no la hay, a partir de otro índice.
// Medido: con el doble de tokens va unas 2,4 veces más lento (2 elevado a 1,25), en la GPU y en el procesador
function estimate(value) {
  const known = option(value).per_second ? option(value) : tokenInfo.options.find((o) => o.per_second);
  if (!known) return null; // aún no se ha medido nada: no hay con qué calcularlo
  const perSecond = known.per_second * (known.tokens / value) ** 1.25;
  return { seconds: tokenInfo.total / perSecond, approximate: known.tokens !== value };
}

function askCompute(value) {
  const time = estimate(value);
  const long = time ? time.seconds > 30 * 60 : tokenInfo.device === "cpu";
  compute.querySelector("h2").textContent = `Calcular el índice de ${value} tokens`;
  $("#compute-text").textContent =
    `Aún no está calculado: hay que pasar ${plural(tokenInfo.total, "foto")} por el modelo con ${value} tokens, con ${deviceText()}.` +
    (time ? ` Tardará ${duration(time.seconds)}${time.approximate ? " (aproximado)" : ""}.` : "");
  $("#compute-warn").textContent =
    (tokenInfo.device === "cpu" ? "Este ordenador no tiene una tarjeta gráfica que el modelo pueda usar: con el procesador va unas 65 veces más lento. " : "") +
    (long ? `${time ? "Es mucho rato" : "Puede tardar horas"}: el ordenador tiene que seguir encendido y el programa abierto (la web se puede cerrar).` : "");
  $("#compute-warn").hidden = !$("#compute-warn").textContent;
  compute.returnValue = "";
  compute.showModal();
  return new Promise((resolve) => compute.addEventListener("close", () => resolve(compute.returnValue === "ok"), { once: true }));
}

async function chooseTokens(value) {
  if (!tokenInfo.options.length || value === tokens) return; // aún no ha llegado /api/tokens: no se sabe qué hay calculado
  if (!option(value)?.computed) {
    if (working) {
      status.textContent = "Espera a que termine lo que está en marcha, o detenlo";
      return;
    }
    if (!(await askCompute(value))) return; // «Cancelar» o Escape: se queda en la opción que había
    return startRefresh(value); // se pasa a esta opción cuando termine; mientras, se sigue buscando en la de antes
  }
  setTokens(value);
  again?.(); // la misma búsqueda, en el otro índice
}
for (const button of tokenButtons) button.onclick = () => chooseTokens(Number(button.dataset.value));

// Al abrir: la opción guardada, si su índice sigue existiendo; si no, la de partida
loadTokens().then(() => {
  const saved = Number(recall("tokens"));
  setTokens(option(saved)?.computed ? saved : tokenInfo.default);
});

// Modo avanzado: siempre se pregunta antes de entrar; para salir basta con volver a pulsar
const advancedButton = $("#advanced");
const advancedAsk = $("#advanced-ask");
function setAdvanced(on) {
  advanced = on;
  advancedButton.setAttribute("aria-pressed", on);
  document.body.classList.toggle("advanced", on); // style.css enseña o esconde tokens, puntuaciones y deslizador
  const before = tokens;
  tokens = on ? chosenTokens : tokenInfo.default;
  if (tokens !== before) return again?.(); // la búsqueda en curso, en el otro índice (y con el deslizador a cero)
  if (!on && again) {
    threshold.value = threshold.min; // en el modo normal no hay filtro: todas, de más a menos parecida
    applyThreshold();
  }
}
advancedButton.onclick = () => {
  if (advanced) return setAdvanced(false);
  advancedAsk.returnValue = ""; // Escape lo deja vacío: cuenta como «Cancelar»
  advancedAsk.showModal();
  advancedAsk.addEventListener("close", () => advancedAsk.returnValue === "ok" && setAdvanced(true), { once: true });
};

// La cabecera cambia de alto (el deslizador, el móvil): los títulos de mes y el árbol se pegan justo debajo
new ResizeObserver(() => document.documentElement.style.setProperty("--top", `${$("#top").offsetHeight}px`)).observe($("#top"));

showLatest();
loadTree();
refreshState().then((data) => data.running && followRefresh()); // si al abrir la página ya se estaba actualizando
