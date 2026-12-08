const $ = (selector) => document.querySelector(selector);
const grid = $("#grid");
const query = $("#query");
const status = $("#status");
const chip = $("#chip");
const viewer = $("#viewer");
const loadMore = $("#load-more");

let shown = []; // fotos de la rejilla, en orden: el visor pasa de una a otra
let current = 0; // posición en shown de la foto abierta en el visor
let currentFolder = null; // <summary> de la carpeta elegida en el árbol
let lastRequest = 0; // para descartar respuestas de búsquedas que ya no importan

const PAGE = 30; // fotos por búsqueda y por cada «Ver más»
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

async function load(url, options, describe) {
  const request = ++lastRequest;
  const data = await fetch(url, options).then((response) => response.json());
  if (request !== lastRequest) return null;
  render(data.results);
  status.textContent = describe(data);
  loadMore.hidden = true; // solo lo enseña loadPaged
  return data;
}

// «Ver más»: la búsqueda de vecinos no admite «del 31 al 60», así que se repite con k más grande
async function loadPaged(makeUrl, options, describe, step, k = step) {
  const data = await load(makeUrl(k), options, describe);
  if (!data) return; // respuesta descartada: ya se pidió otra cosa
  loadMore.hidden = data.results.length < k; // si llegan menos de las pedidas, no hay más
  loadMore.onclick = () => loadPaged(makeUrl, options, describe, step, k + step);
}

function render(results) {
  shown = results;
  grid.replaceChildren(
    ...results.map((photo, index) => {
      const card = document.createElement("button");
      card.className = "card";
      card.innerHTML = `<img src="${photo.thumb}" loading="lazy" alt="">`;
      if (photo.score !== undefined) {
        card.insertAdjacentHTML("beforeend", `<span class="score">${photo.score.toFixed(2)}</span>`);
      }
      card.onclick = () => openViewer(index);
      return card;
    }),
  );
}

function setChip(src) {
  chip.hidden = !src;
  if (src) chip.querySelector("img").src = src;
}

function showLatest() {
  setChip(null);
  selectFolder(null);
  return loadPaged((k) => `/api/photos?limit=${k}`, {}, (d) => `${plural(d.results.length, "foto")} recientes`, 60);
}

function searchText(text) {
  setChip(null);
  selectFolder(null);
  if (!text.trim()) return showLatest();
  const url = (k) => `/api/search?q=${encodeURIComponent(text)}&k=${k}`;
  loadPaged(url, {}, (d) => `${plural(d.results.length, "foto")} · ${d.ms} ms`, PAGE);
}

function searchSimilar(photo) {
  query.value = "";
  setChip(photo.thumb);
  selectFolder(null);
  loadPaged((k) => `/api/similar/${photo.id}?k=${k}`, {}, (d) => `${plural(d.results.length, "foto")} parecidas · ${d.ms} ms`, PAGE);
}

function searchByImage(file) {
  query.value = "";
  setChip(URL.createObjectURL(file));
  selectFolder(null);
  const body = new FormData();
  body.append("file", file);
  const url = (k) => `/api/search-by-image?k=${k}`; // cada «Ver más» vuelve a enviar la foto
  loadPaged(url, { method: "POST", body }, (d) => `${plural(d.results.length, "foto")} parecidas · ${d.ms} ms`, PAGE);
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
  $("#viewer-count").textContent = `${index + 1} / ${shown.length}`;
  $("#prev").disabled = index === 0; // sin dar la vuelta: en los extremos la flecha desaparece
  $("#next").disabled = index === shown.length - 1;
  for (const near of [shown[index - 1], shown[index + 1]]) {
    if (near) new Image().src = original(near); // precarga: el paso a la vecina es instantáneo
  }
}

function step(delta) {
  const index = current + delta;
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

function selectFolder(summary) {
  currentFolder?.classList.remove("current");
  currentFolder = summary;
  summary?.classList.add("current");
}

function showFolder(folder, summary) {
  query.value = "";
  setChip(null);
  selectFolder(summary);
  const url = `/api/photos?folder=${encodeURIComponent(folder.path)}`;
  load(url, {}, (d) => `${plural(d.results.length, "foto")} en ${folder.name}`);
}

function folderNode(folder, open) {
  const details = document.createElement("details");
  const summary = document.createElement("summary");
  summary.innerHTML = "<span></span><small></small>";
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

async function loadTree() {
  const root = await fetch("/api/folders").then((response) => response.json());
  selectFolder(null);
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

$("#scores").onchange = (event) => document.body.classList.toggle("show-scores", event.target.checked);

showLatest();
loadTree();
refreshState().then((data) => data.running && followRefresh()); // si al abrir la página ya se estaba actualizando
