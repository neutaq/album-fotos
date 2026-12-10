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
  filter.hidden = true; // solo lo enseña loadSearch
  return data;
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
  found = { ...data, label };
  const scores = data.results.map((photo) => photo.score);
  threshold.max = scores[0] ?? 1; // la más parecida va primero
  threshold.min = Math.floor((scores.at(-1) ?? 0) * 100) / 100;
  threshold.value = threshold.min; // al empezar, todas: eres tú quien decide dónde cortar
  filter.hidden = !scores.length;
  applyThreshold();
}

function applyThreshold() {
  const min = Number(threshold.value);
  const visible = found.results.filter((photo) => photo.score >= min);
  render(visible);
  $("#threshold-value").textContent = min.toLocaleString("es-ES", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const of = visible.length < found.results.length ? ` de ${found.results.length}` : "";
  status.textContent = `${plural(visible.length, "foto")}${of}${found.label} · ${found.ms} ms`;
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
  setChip(null);
  selectFolder(null);
  allPhotos.classList.add("current");
  const url = (offset) => `/api/photos?limit=${PAGE}&offset=${offset}`;
  const more = (offset) => fetch(url(offset)).then((response) => response.json()).then((data) => data.results);
  return load(url(0), {}, (d) => `${plural(d.total, "foto")} recientes`, more, true);
}

function searchText(text) {
  setChip(null);
  selectFolder(null);
  if (!text.trim()) return showLatest();
  loadSearch(`/api/search?q=${encodeURIComponent(text)}&k=${ALL}`, {}, "");
}

function searchSimilar(photo) {
  query.value = "";
  setChip(photo.thumb);
  selectFolder(null);
  loadSearch(`/api/similar/${photo.id}?k=${ALL}`, {}, " parecidas");
}

function searchByImage(file) {
  query.value = "";
  setChip(URL.createObjectURL(file));
  selectFolder(null);
  const body = new FormData();
  body.append("file", file);
  loadSearch(`/api/search-by-image?k=${ALL}`, { method: "POST", body }, " parecidas");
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
  showLatest();
  query.focus();
};

// Visor a pantalla completa
const original = (photo) => `/api/photos/${photo.id}/original`;

function showPhoto(index) {
  current = index;
  const photo = shown[index];
  resetZoom(); // cada foto empieza ajustada a la ventana
  photoImg.src = original(photo);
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
  if (!viewer.open || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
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

// Arrastrar una foto desde el escritorio
const drop = $("#drop");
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
  const file = event.dataTransfer.files[0];
  if (file?.type.startsWith("image/")) searchByImage(file);
});

// Árbol de carpetas: un <details> por carpeta, que el navegador abre y cierra sin JavaScript
const tree = $("#tree");
const allPhotos = $("#all");

function selectFolder(summary) {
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
const progress = $("#progress");
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const refreshState = () => fetch("/api/refresh").then((response) => response.json());

async function followRefresh() {
  refresh.disabled = true;
  progress.hidden = false;
  try {
    let data = await refreshState();
    while (data.running) {
      if (data.total) {
        progress.max = data.total;
        progress.value = data.done;
        status.textContent = `Actualizando fotos… ${data.done}/${data.total}`;
      } else {
        progress.removeAttribute("value"); // sin valor, la barra no indica cuánto falta
        status.textContent = "Buscando cambios…";
      }
      await wait(500);
      data = await refreshState();
    }
    if (data.error) {
      status.textContent = data.error;
      return;
    }
    query.value = "";
    await Promise.all([showLatest(), loadTree()]);
    const { added, removed, total } = data.result;
    status.textContent = `${plural(added, "nueva")} · ${plural(removed, "quitada")} · ${plural(total, "foto")}`;
  } catch {
    status.textContent = "No se ha podido actualizar";
  } finally {
    refresh.disabled = false;
    progress.hidden = true;
  }
}

refresh.onclick = async () => {
  const response = await fetch("/api/refresh", { method: "POST" }).catch(() => null);
  if (response?.ok || response?.status === 409) followRefresh(); // 409: ya había una en marcha y se sigue esa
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

// La cabecera cambia de alto (el deslizador, el móvil): los títulos de mes y el árbol se pegan justo debajo
new ResizeObserver(() => document.documentElement.style.setProperty("--top", `${$("#top").offsetHeight}px`)).observe($("#top"));

showLatest();
loadTree();
refreshState().then((data) => data.running && followRefresh()); // si al abrir la página ya se estaba actualizando
