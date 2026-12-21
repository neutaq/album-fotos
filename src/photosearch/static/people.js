// Personas: la lista del panel lateral, el modo «Poner nombres» (grupos, preguntas y dudas) y las caras del visor.
// Se carga después de app.js y usa sus funciones: $, load, plural, openViewer…

const peopleSide = $("#people-side");
const peopleList = $("#people-list");
const peopleView = $("#people-view");
const peopleCards = $("#people-cards");
const personBar = $("#person-bar");
const SEEN = 24; // caras que se enseñan de cada grupo: solo estas cuentan como confirmadas, porque son las que se han mirado

let people = []; // [{id, name, photos, cover}], por orden alfabético
let chosen = []; // los id de las personas elegidas: se ven, y se buscan, las fotos en las que salen todas
const GROUPS = 20; // grupos que se enseñan de cada vez
let groupLimit = GROUPS;
let tab = "groups";
let scanning = false; // se están buscando caras: las nuevas aún no se han reconocido
let peopleRequest = 0; // para descartar respuestas que ya no importan

const crop = (id) => `/faces/${id}.jpg`;
const personName = (id) => people.find((p) => p.id === id)?.name ?? "";

// Crea un elemento. El texto va siempre con textContent: un nombre nunca se lee como HTML
function make(tag, className = "", text = "") {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  if (tag === "button") element.type = "button";
  if (tag === "img") element.alt = "";
  return element;
}

const icon = (name) => `<svg><use href="#i-${name}"/></svg>`;

function action(text, onclick, primary = false) {
  const button = make("button", primary ? "tool primary" : "tool", text);
  button.onclick = onclick;
  return button;
}

async function post(url, body = {}) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  }).catch(() => null);
  const data = response ? await response.json().catch(() => ({})) : {};
  if (response?.ok) setPeople(data.people);
  else if (response?.status !== 409) status.textContent = typeof data.detail === "string" ? data.detail : "No se ha podido guardar";
  return { ok: !!response?.ok, status: response?.status, detail: data.detail };
}

function setPeople(list) {
  people = list;
  choose(chosen.filter((id) => people.some((p) => p.id === id)));
  $("#people-names").replaceChildren(...people.map((p) => Object.assign(make("option"), { value: p.name })));
  peopleList.replaceChildren(
    ...people.map((p) => {
      const button = make("button", chosen.includes(p.id) ? "current" : "");
      const face = make("img");
      face.src = crop(p.cover);
      button.append(face, make("span", "", p.name), make("small", "", String(p.photos)));
      button.onclick = () => showPerson(p);
      return button;
    }),
  );
  showPersonBar();
}

async function loadPeople() {
  const data = await fetch("/api/people").then((response) => response.json());
  peopleSide.hidden = !data.faces; // aún no se han buscado caras: no hay a quién poner nombre
  setPeople(data.people);
}

// Apunta quiénes están elegidos. Con «within», app.js añade el filtro a cualquier búsqueda sin saber de personas
const placeholder = query.placeholder;
function choose(ids) {
  chosen = ids;
  const names = new Intl.ListFormat("es").format(ids.map(personName)); // «Ana, Luis y Eva»
  within = ids.length ? { params: ids.map((id) => `&person=${id}`).join(""), label: ` de ${names}`, show: showChosen } : null;
  query.placeholder = ids.length ? `Busca en las fotos de ${names}` : placeholder;
}

// Sus fotos, con la misma rejilla que todo lo demás
function showChosen() {
  query.value = "";
  setChip(null);
  selectFolder(null, true); // «true»: las personas elegidas se quedan
  again = null;
  const { params, label } = within;
  load(`/api/photos?${params.slice(1)}`, {}, (d) => `${plural(d.results.length, "foto")}${label}`, null, true);
}

// Cambia de personas. Si hay una búsqueda escrita se repite con ellas: da igual qué se elija antes, la persona o el texto
function pick(ids) {
  const searching = query.value.trim() || !chip.hidden ? again : null;
  choose(ids);
  setPeople(people);
  closeDrawer();
  scrollTo(0, 0);
  if (searching) return searching();
  return ids.length ? showChosen() : showLatest();
}
const showPerson = (p) => pick([p.id]);

function showPersonBar() {
  personBar.hidden = !chosen.length;
  $("#person-rename").hidden = $("#person-forget").hidden = chosen.length !== 1; // con varias no se sabría a quién
  $("#chosen").replaceChildren(
    ...chosen.map((id) => {
      const box = make("div");
      const face = make("img");
      face.src = crop(people.find((p) => p.id === id).cover);
      const remove = make("button", "icon");
      remove.title = `Quitar a ${personName(id)} de la búsqueda`;
      remove.setAttribute("aria-label", remove.title);
      remove.innerHTML = icon("x");
      remove.onclick = () => pick(chosen.filter((other) => other !== id));
      box.append(face, make("strong", "", personName(id)), remove);
      return box;
    }),
  );
  fillCompanions();
}

// «Añadir a…» solo ofrece a quien sale con los elegidos en alguna foto: así nunca queda vacío
const personAdd = $("#person-add");
async function fillCompanions() {
  const params = within?.params;
  personAdd.hidden = true;
  if (!params) return;
  const data = await fetch(`/api/people/together?${params.slice(1)}`).then((response) => (response.ok ? response.json() : null)).catch(() => null);
  if (params !== within?.params || !data?.people.length) return; // mientras tanto se ha elegido a otra persona
  personAdd.replaceChildren(new Option("Añadir a…", ""), ...data.people.map((p) => new Option(`${p.name} (${plural(p.photos, "foto")})`, p.id)));
  personAdd.hidden = false;
}
personAdd.onchange = () => personAdd.value && pick([...chosen, Number(personAdd.value)]);

document.addEventListener("photos-view", (event) => { // se va a enseñar otra cosa: carpetas, búsqueda, recientes…
  document.body.classList.remove("naming");
  peopleView.hidden = true;
  $("#naming").classList.remove("current");
  peopleRequest++;
  if (event.detail.searching || !chosen.length) return;
  choose([]);
  for (const button of peopleList.children) button.classList.remove("current");
  showPersonBar();
});

// Cambiar el nombre, juntar dos personas o quitar una
const personAsk = $("#person-ask");
function askPerson({ title, text = "", value = null, ok }) {
  const input = personAsk.querySelector("input");
  personAsk.querySelector("h2").textContent = title;
  personAsk.querySelector("p").textContent = text;
  personAsk.querySelector("p").hidden = !text;
  personAsk.querySelector('[value="ok"]').textContent = ok;
  input.hidden = value === null;
  input.value = value ?? "";
  personAsk.returnValue = "";
  personAsk.showModal();
  if (value !== null) input.select();
  return new Promise((resolve) =>
    personAsk.addEventListener("close", () => resolve(personAsk.returnValue === "ok" ? input.value.trim() || true : null), { once: true }),
  );
}
$("#person-cancel").onclick = () => personAsk.close("");

$("#person-rename").onclick = async () => {
  const old = people.find((p) => p.id === chosen[0]);
  const name = await askPerson({ title: "Cambiar nombre", value: old.name, ok: "Guardar" });
  if (!name || name === true || name === old.name) return;
  let result = await post(`/api/people/${old.id}/rename`, { name });
  if (result.status === 409) { // ya existe: quizá son la misma persona, nombrada dos veces
    const same = await askPerson({
      title: `¿${old.name} y ${name} son la misma persona?`,
      text: `Ya hay una persona que se llama ${name}. Si son la misma, sus fotos se juntan. No se puede deshacer.`,
      ok: "Sí, juntarlas",
    });
    if (!same) return;
    result = await post(`/api/people/${old.id}/rename`, { name, merge: true });
  }
  const now = people.find((p) => p.name.toLocaleLowerCase("es") === name.toLocaleLowerCase("es"));
  if (result.ok && now) showPerson(now);
};

$("#person-forget").onclick = async () => {
  const old = people.find((p) => p.id === chosen[0]);
  const sure = await askPerson({
    title: `¿Quitar a ${old.name}?`,
    text: "Sus caras vuelven a quedarse sin nombre. Las fotos no se tocan.",
    ok: "Quitar",
  });
  if (sure && (await post(`/api/people/${old.id}/forget`)).ok) showLatest();
};

// ——— Modo «Poner nombres» ———

const HELP = {
  hidden: "Las caras que has apartado. Ponles nombre cuando quieras o descarta a quien no conozcas. Si el álbum reconoce a alguien, saldrá solo de aquí.",
  discarded: "Gente que no te interesa: el álbum no le pone nombre ni pregunta por ella. Si descartaste a alguien por error, recupéralo o ponle nombre.",
  groups:
    "Cada grupo parece la misma persona. Si alguna cara no lo es, púlsala para quitarla, y después escribe el nombre. " +
    "El álbum buscará a esa persona en las demás fotos.",
  questions: "Aquí el álbum no está seguro. Con cada respuesta aprende a reconocer mejor a esa persona.",
  doubts: "Nombres que parecen equivocados. Míralos y corrígelos si hace falta: el álbum nunca cambia lo que tú has puesto.",
};

$("#naming").onclick = () => {
  lastRequest++; // si había una búsqueda en camino, ya no interesa
  query.value = "";
  setChip(null);
  selectFolder(null);
  again = null;
  closeDrawer();
  status.textContent = "";
  document.body.classList.add("naming");
  $("#naming").classList.add("current");
  peopleView.hidden = false;
  showTab("groups");
};

const tabs = document.querySelectorAll("#people-tabs button");
for (const button of tabs) button.onclick = () => showTab(button.dataset.tab);

function showTab(name) {
  tab = name;
  groupLimit = GROUPS;
  hideUndo();
  status.textContent = "";
  for (const button of tabs) button.setAttribute("aria-selected", button.dataset.tab === (name === "discarded" ? "hidden" : name));
  $("#people-help").textContent = HELP[name];
  showScanning();
  peopleCards.replaceChildren(make("p", "why", "Buscando…"));
  scrollTo(0, 0);
  return fillTab();
}

// Vuelve a pedir lo que falta por hacer en la pestaña abierta
async function fillTab() {
  const request = ++peopleRequest;
  const data = await fetch(`/api/people/${tab}${tab === "groups" || tab in SET_ASIDE ? `?limit=${groupLimit}` : ""}`).then((response) => (response.ok ? response.json() : null)).catch(() => null);
  if (request !== peopleRequest) return;
  if (!data) return peopleCards.replaceChildren(make("p", "why", "No se ha podido cargar"));
  const cards = { groups: groupCards, hidden: groupCards, discarded: groupCards, questions: questionCards, doubts: doubtCards }[tab](data);
  peopleCards.replaceChildren(...cards);
}

const nothing = (text) => [make("p", "why", text)];

// Una cara que se puede pulsar, con una lupa para ver la foto entera
function faceCard(face, onclick) {
  const box = make("div", "face");
  const button = make("button");
  const image = make("img");
  image.loading = "lazy";
  image.src = crop(face.id);
  button.append(image);
  button.onclick = () => onclick?.(box);
  const see = make("button", "icon see");
  see.title = "Ver la foto";
  see.setAttribute("aria-label", "Ver la foto");
  see.innerHTML = icon("search");
  see.onclick = () => peek(face);
  box.append(button, see);
  return box;
}

// Abre la foto de una cara en el visor, con los recuadros puestos
function peek(face) {
  shown = [{ id: face.photo_id, taken_at: null }];
  total = 1;
  nextPage = null;
  showBoxes(true, false);
  openViewer(0);
}

const SET_ASIDE = { hidden: "No has apartado ninguna cara.", discarded: "No has descartado ninguna cara." };

function groupCards({ total: count, groups, discarded }) {
  const cards = groups.length ? groups.map(groupCard) : nothing(SET_ASIDE[tab] ?? "No quedan grupos de caras sin nombre.");
  const line = make("div", "line");
  const left = count - groups.length;
  if (left > 0) {
    const more = action(`Ver ${Math.min(GROUPS, left)} grupos más (quedan ${number(left)})`, () => {
      more.disabled = true;
      groupLimit += GROUPS;
      fillTab();
    });
    line.append(more);
  }
  if (tab === "groups" && count) line.append(action("Descartar todos los que quedan", () => discardAll(line)));
  if (discarded) line.append(action(`Ver ${plural(discarded, "cara")} ${discarded === 1 ? "descartada" : "descartadas"}`, () => showTab("discarded")));
  if (line.children.length) cards.push(line);
  return cards;
}

function groupCard(group) {
  const panel = make("form", "panel");
  const seen = group.slice(0, SEEN);
  const out = new Set(); // las que el usuario ha quitado: no son esta persona
  const title = make("h3", "", "¿Quién es?");
  title.append(make("small", "", `${plural(group.length, "cara")}${group.length > SEEN ? ` · aquí, las ${SEEN} más claras` : ""}`));
  const faces = make("div", "faces");
  for (const face of seen) {
    faces.append(
      faceCard(face, (box) => {
        out.has(face.id) ? out.delete(face.id) : out.add(face.id);
        box.classList.toggle("out", out.has(face.id));
      }),
    );
  }
  const name = make("input");
  name.placeholder = "Nombre";
  name.maxLength = 60;
  name.setAttribute("list", "people-names");
  name.setAttribute("aria-label", "Nombre de esta persona");
  name.autocomplete = "off";
  const save = make("button", "tool primary", "Guardar");
  save.type = "submit";
  const line = make("div", "line");
  const kept = () => group.filter((face) => !out.has(face.id)).map((face) => face.id); // también las que no caben en la tarjeta
  line.append(
    name,
    save,
    ...(tab === "groups" ? [action("Más adelante", () => setAside("hide", kept(), panel))] : []),
    tab === "discarded"
      ? action("Recuperar", () => kept().length && finish("/api/faces/restore", { faces: kept() }, panel, "Recuperadas: están otra vez en «¿Quién es?»"))
      : action("Descartar", () => setAside("discard", kept(), panel)),
  );
  panel.append(title, faces, line);
  panel.onsubmit = async (event) => {
    event.preventDefault();
    const yes = seen.filter((face) => !out.has(face.id)).map((face) => face.id);
    if (!name.value.trim()) return name.focus();
    if (!yes.length) return (status.textContent = "Has quitado todas las caras: no queda ninguna a la que poner nombre");
    if (tab in SET_ASIDE && !(await post("/api/faces/restore", { faces: kept() })).ok) return; // las que no se ven, a reconocer como las demás
    finish("/api/faces/name", { faces: yes, name: name.value, not_faces: [...out] }, panel, `Guardado: ${name.value.trim()}`);
  };
  return panel;
}

// Guarda, quita la tarjeta ya resuelta y trae lo que quede: con un nombre nuevo, otros grupos pueden haberse resuelto solos
async function finish(url, body, card, message = "") {
  hideUndo();
  card.inert = true; // sin dobles clics mientras se guarda
  const { ok } = await post(url, body);
  if (!ok) return (card.inert = false);
  status.textContent = message;
  card.remove();
  await fillTab();
  return true;
}

// Todos los grupos de golpe, también los que aún no se han enseñado. Las caras de «¿Es…?» se respetan: pueden ser de alguien conocido
async function discardAll(line) {
  line.inert = true;
  const ask = (what) => fetch(`/api/people/${what}?limit=100000`).then((response) => (response.ok ? response.json() : null)).catch(() => null);
  const [all, pending] = await Promise.all([ask("groups"), ask("questions")]);
  line.inert = false;
  if (!all || !pending) return (status.textContent = "No se ha podido cargar");
  const asked = new Set(pending.questions.map((question) => question.id));
  const ids = all.groups.flat().map((face) => face.id).filter((id) => !asked.has(id));
  if (!ids.length) return (status.textContent = "Solo quedan caras por las que se pregunta en «¿Es…?»");
  const sure = await askPerson({
    title: all.total === 1 ? "¿Descartar el grupo que queda?" : `¿Descartar los ${number(all.total)} grupos que quedan?`,
    text:
      `Son ${plural(ids.length, "cara")}, también las de los grupos que aún no has visto. No se borra ninguna foto, ` +
      "y puedes recuperarlas desde «Más adelante».",
    ok: "Descartar",
  });
  if (sure) setAside("discard", ids, line);
}

// «Más adelante» y «Descartar», con marcha atrás: el aviso sigue ahí hasta que se hace otra cosa
const undo = $("#undo");
const hideUndo = () => (undo.hidden = true);
async function setAside(how, ids, card) {
  const from = tab;
  if (!ids.length || !(await finish(`/api/faces/${how}`, { faces: ids }, card)) || tab !== from) return;
  const done = ids.length === 1 ? "descartada" : "descartadas";
  undo.querySelector("span").textContent = `${plural(ids.length, "cara")} ${how === "hide" ? "para más adelante" : done}`;
  undo.querySelector("button").onclick = async () => {
    hideUndo();
    if ((await post(`/api/faces/${from === "hidden" ? "hide" : "restore"}`, { faces: ids })).ok) fillTab(); // a la lista de donde salieron
  };
  undo.hidden = false;
}

function questionCards({ questions }) {
  if (!people.length) return nothing("Primero pon nombre a algún grupo en «¿Quién es?».");
  if (!questions.length) return nothing("No hay preguntas pendientes.");
  const byPerson = Map.groupBy ? Map.groupBy(questions, (q) => q.person_id) : groupBy(questions);
  return [...byPerson].map(([id, list]) => questionPanel(id, list));
}
function groupBy(questions) { // navegadores de antes de 2024
  const map = new Map();
  for (const q of questions) map.set(q.person_id, [...(map.get(q.person_id) ?? []), q]);
  return map;
}

function questionPanel(id, list) {
  const panel = make("div", "panel");
  const title = make("h3");
  const face = make("img");
  face.src = crop(people.find((p) => p.id === id)?.cover);
  title.append(face, make("span", "", `¿Es ${personName(id)}?`));
  const faces = make("div", "faces");
  const left = new Set(list.map((question) => question.id));
  const answer = async (url, ids, boxes) => {
    for (const box of boxes) box.inert = true;
    const body = { faces: ids, name: personName(id), person: id };
    if (!(await post(url, body)).ok) return boxes.forEach((box) => (box.inert = false));
    for (const box of boxes) box.remove();
    for (const face of ids) left.delete(face);
    if (left.size) return;
    panel.remove();
    if (!peopleCards.children.length) fillTab(); // contestadas todas: puede haber otras nuevas
  };
  for (const question of list) {
    const box = faceCard(question, () => peek(question));
    const buttons = make("div", "answers");
    buttons.append(
      action("Sí", () => answer("/api/faces/name", [question.id], [box])),
      action("No", () => answer("/api/faces/reject", [question.id], [box])),
    );
    box.append(buttons);
    box.insertAdjacentHTML("beforeend", `<span class="score">${question.score.toFixed(2)}</span>`); // solo se ve en el modo avanzado
    faces.append(box);
  }
  const line = make("div", "line");
  if (list.length > 1) line.append(action("Sí a todas las que quedan", () => answer("/api/faces/name", [...left], [...faces.children])));
  panel.append(title, faces, line);
  return panel;
}

const WHY = {
  repeated: (d) => `${personName(d.person_id)} sale dos veces en esta foto. Si no es un espejo o un montaje, una de las dos está mal.`,
  other: (d) => `Pone ${personName(d.person_id)}, pero se parece más a ${personName(d.other_id)}.`,
};

function doubtCards({ doubts }) {
  if (!doubts.length) return nothing("No hay ninguna duda: todos los nombres parecen correctos.");
  return doubts.map((doubt, i) => {
    const panel = make("div", "panel");
    const columns = make("div", "doubt");
    const right = make("div");
    const big = make("img", "big");
    big.src = crop(doubt.id);
    const line = make("div", "line");
    line.append(make("span", "", "Esta cara es:"), personSelect(doubt, panel));
    const buttons = make("div", "line");
    buttons.append(action("Está bien", () => finish("/api/faces/accept", { faces: [doubt.id] }, panel), true));
    right.append(make("p", "why", WHY[doubt.reason](doubt)), big, line, buttons);
    columns.append(framed(doubt), right);
    panel.append(make("h3", "", `Duda ${i + 1} de ${doubts.length}`), columns);
    return panel;
  });
}

// La lista para corregir: las personas, dejarla sin nombre o escribir uno nuevo
function personSelect(face, panel) {
  const select = make("select");
  select.setAttribute("aria-label", "Esta cara es");
  if (!face.person_id) select.append(new Option("Sin nombre", "now"));
  for (const p of people) select.append(new Option(p.name, p.id));
  if (face.person_id) select.append(new Option("Otra persona (sin nombre)", "nobody"));
  select.append(new Option("Nombre nuevo…", "new"));
  const before = face.person_id ? String(face.person_id) : "now";
  select.value = before;
  select.onchange = async () => {
    const value = select.value;
    if (value === "nobody") return finish("/api/faces/reject", { faces: [face.id], person: face.person_id }, panel);
    const name = value === "new" ? await askPerson({ title: "¿Cómo se llama?", value: "", ok: "Guardar" }) : personName(Number(value));
    if (!name || name === true) return (select.value = before);
    finish("/api/faces/name", { faces: [face.id], name }, panel);
  };
  return select;
}

// La foto entera con la cara señalada
function framed(face) {
  const frame = make("div", "framed");
  const image = make("img");
  image.loading = "lazy";
  image.src = `/thumbs/${face.photo_id}.jpg`;
  frame.append(image, place(make("i"), face));
  frame.onclick = () => peek(face);
  return frame;
}

function place(element, { x, y, w, h }) { // el recuadro va en proporción: vale para cualquier tamaño de la foto
  Object.assign(element.style, { left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` });
  return element;
}

// ——— Las caras de la foto abierta en el visor ———

const boxes = $("#boxes");
const boxesButton = $("#show-faces");
let boxesPhoto = null; // la foto cuyas caras se enseñan

function showBoxes(on, save = true) {
  boxesButton.setAttribute("aria-pressed", on);
  boxes.hidden = !on;
  if (save) remember("faces", on ? "1" : null);
  if (on) fitBoxes();
}
boxesButton.onclick = () => showBoxes(boxes.hidden);
viewer.addEventListener("close", () => {
  showBoxes(recall("faces") === "1", false); // la lupa los enciende solo para esa foto
  if (changed) reloadAfterChange();
});
showBoxes(recall("faces") === "1", false);

viewer.addEventListener("photo", (event) => {
  boxesPhoto = event.detail;
  boxes.replaceChildren();
  boxesButton.hidden = true;
  loadBoxes();
});

async function loadBoxes() {
  const photo = boxesPhoto;
  const data = await fetch(`/api/photos/${photo.id}/faces`).then((response) => response.json()).catch(() => null);
  if (photo !== boxesPhoto || !data) return; // ya se ha pasado a otra foto
  boxesButton.hidden = !data.faces.length;
  boxesButton.querySelector("span").textContent = plural(data.faces.length, "cara");
  boxes.replaceChildren(
    ...data.faces.map((face) => {
      const button = place(make("button", face.name ? "" : "unknown"), face);
      button.append(make("span", "", face.name ?? "¿Quién es?"));
      button.onclick = () => !gesture?.moved && askFace(face); // arrastrando la foto ampliada no se abre
      return button;
    }),
  );
  fitBoxes();
}

// Los recuadros ocupan justo lo que la foto, con el mismo zoom. Con --zoom, los bordes y los nombres no engordan
function fitBoxes() {
  boxes.style.width = `${photoImg.offsetWidth}px`;
  boxes.style.height = `${photoImg.offsetHeight}px`;
  boxes.style.transform = photoImg.style.transform;
  boxes.style.setProperty("--zoom", zoom.s);
}
new ResizeObserver(fitBoxes).observe(photoImg);
stage.addEventListener("zoom", fitBoxes);

// Corregir una cara
const faceAsk = $("#face-ask");
const faceName = $("#face-name");
let asked = null;
let changed = false; // al cerrar el visor, lo de detrás puede haber cambiado
let gone = false; // era la última cara de la persona elegida: ya no hay fotos suyas que enseñar

function askFace(face) {
  asked = face;
  faceAsk.querySelector("img").src = crop(face.id);
  faceName.value = face.name ?? "";
  $("#face-note").textContent =
    face.source === "auto" ? `El nombre lo ha puesto el álbum. Si es ${face.name}, pulsa «Guardar» para confirmarlo.` : "";
  $("#face-note").hidden = face.source !== "auto";
  $("#face-not").hidden = !face.name;
  $("#face-hide").hidden = !!face.name; // con nombre no tiene sentido apartarla: para eso está «No es…»
  $("#face-not").textContent = `No es ${face.name}`;
  faceAsk.returnValue = "";
  faceAsk.showModal();
  faceName.select();
}

async function saveFace(url, body) {
  const before = chosen.length;
  const { ok } = await post(url, { faces: [asked.id], ...body });
  if (!ok) return;
  changed = true;
  if (before && !chosen.length) gone = true;
  loadBoxes();
}
faceAsk.addEventListener("close", () => {
  if (faceAsk.returnValue === "ok" && faceName.value.trim()) saveFace("/api/faces/name", { name: faceName.value });
});
$("#face-not").onclick = () => {
  faceAsk.close("");
  saveFace("/api/faces/reject", { person: asked.person_id });
};
$("#face-hide").onclick = () => {
  faceAsk.close("");
  saveFace("/api/faces/hide", {});
};

function reloadAfterChange() {
  changed = false;
  if (!peopleView.hidden) fillTab();
  else if (chosen.length) pick(chosen);
  else if (gone) showLatest();
  gone = false;
}

// «¿Quién es?» puede preguntar por gente que ya tiene nombre hasta que acabe la búsqueda de caras
function showScanning() {
  $("#scanning").hidden = !(scanning && tab === "groups");
}

loadPeople();
document.addEventListener("scanning", () => {
  scanning = true;
  showScanning();
});
document.addEventListener("updated", () => { // ha terminado «Actualizar fotos»: puede haber caras nuevas
  scanning = false;
  showScanning();
  loadPeople();
  if (!peopleView.hidden) fillTab();
});
