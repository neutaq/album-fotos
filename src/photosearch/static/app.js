const $ = (selector) => document.querySelector(selector);
const grid = $("#grid");
const query = $("#query");
const status = $("#status");
const chip = $("#chip");
const viewer = $("#viewer");

let current = null; // foto abierta en el visor
let currentFolder = null; // <summary> de la carpeta elegida en el árbol
let lastRequest = 0; // para descartar respuestas de búsquedas que ya no importan

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

async function load(url, options, describe) {
  const request = ++lastRequest;
  const data = await fetch(url, options).then((response) => response.json());
  if (request !== lastRequest) return;
  render(data.results);
  status.textContent = describe(data);
}

function render(results) {
  grid.replaceChildren(
    ...results.map((photo) => {
      const card = document.createElement("button");
      card.className = "card";
      card.innerHTML = `<img src="${photo.thumb}" loading="lazy" alt="">`;
      if (photo.score !== undefined) {
        card.insertAdjacentHTML("beforeend", `<span class="score">${photo.score.toFixed(2)}</span>`);
      }
      card.onclick = () => openViewer(photo);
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
  return load("/api/photos", {}, (d) => `${plural(d.results.length, "foto")} recientes`);
}

function searchText(text) {
  setChip(null);
  selectFolder(null);
  if (!text.trim()) return showLatest();
  load(`/api/search?q=${encodeURIComponent(text)}`, {}, (d) => `${plural(d.results.length, "foto")} · ${d.ms} ms`);
}

function searchSimilar(photo) {
  query.value = "";
  setChip(photo.thumb);
  selectFolder(null);
  load(`/api/similar/${photo.id}`, {}, (d) => `${plural(d.results.length, "foto")} parecidas · ${d.ms} ms`);
}

function searchByImage(file) {
  query.value = "";
  setChip(URL.createObjectURL(file));
  selectFolder(null);
  const body = new FormData();
  body.append("file", file);
  load("/api/search-by-image", { method: "POST", body }, (d) => `${plural(d.results.length, "foto")} parecidas · ${d.ms} ms`);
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

// Visor
function openViewer(photo) {
  current = photo;
  $("#viewer-img").src = `/api/photos/${photo.id}/original`;
  $("#viewer-date").textContent = photo.taken_at
    ? new Date(photo.taken_at).toLocaleDateString("es-ES", { dateStyle: "long" })
    : "";
  viewer.showModal();
}
$("#more").onclick = () => {
  viewer.close();
  searchSimilar(current);
};
$("#close").onclick = () => viewer.close();
viewer.addEventListener("click", (event) => {
  if (event.target === viewer) viewer.close();
});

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
