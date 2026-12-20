// Construye el menú lateral, numera las líneas de código y añade los enlaces anterior/siguiente.
// Así cada página solo contiene su propio contenido.

const PAGES = [
  { group: "Empieza aquí", file: "index.html", label: "Visión general" },
  { group: "Empieza aquí", file: "conceptos.html", label: "Conceptos de IA" },
  { group: "Empieza aquí", file: "comprobaciones.html", label: "Cómo se ha comprobado" },
  { group: "El núcleo (Python)", file: "embedder.html", label: "embedder.py", code: true, detail: "embedder_exp_detallada.html" },
  { group: "El núcleo (Python)", file: "db.html", label: "db.py", code: true, detail: "db_exp_detallada.html" },
  { group: "El núcleo (Python)", file: "indexer.html", label: "indexer.py", code: true, detail: "indexer_exp_detallada.html" },
  { group: "El núcleo (Python)", file: "app.html", label: "app.py", code: true, detail: "app_exp_detallada.html" },
  { group: "El núcleo (Python)", file: "faces.html", label: "faces.py", code: true, detail: "faces_exp_detallada.html" },
  { group: "El núcleo (Python)", file: "people.html", label: "people.py", code: true, detail: "people_exp_detallada.html" },
  { group: "El núcleo (Python)", file: "cli.html", label: "cli.py", code: true, detail: "cli_exp_detallada.html" },
  { group: "El núcleo (Python)", file: "launcher.html", label: "launcher.py", code: true, detail: "launcher_exp_detallada.html" },
  { group: "El núcleo (Python)", file: "init.html", label: "__init__.py", code: true },
  { group: "La web", file: "static-index.html", label: "static/index.html", code: true },
  { group: "La web", file: "static-app.html", label: "static/app.js", code: true },
  { group: "La web", file: "static-people.html", label: "static/people.js", code: true },
  { group: "La web", file: "static-style.html", label: "static/style.css", code: true },
  { group: "Utilidades", file: "download-sample-photos.html", label: "download_sample_photos.py", code: true, detail: "download_sample_photos_exp_detallada.html" },
  { group: "Utilidades", file: "manual-pdf.html", label: "manual_pdf.py", code: true, detail: "manual_pdf_exp_detallada.html" },
  { group: "Utilidades", file: "readme-capturas.html", label: "readme_capturas.py", code: true, detail: "readme_capturas_exp_detallada.html" },
  { group: "Utilidades", file: "build-exe.html", label: "build_exe.py", code: true, detail: "build_exe_exp_detallada.html" },
  { group: "Proyecto y configuración", file: "pyproject.html", label: "pyproject.toml", code: true },
  { group: "Proyecto y configuración", file: "uv-lock.html", label: "uv.lock y .python-version", code: true },
  { group: "Proyecto y configuración", file: "repo.html", label: "README, LICENSE, .gitignore", code: true },
  { group: "Python en detalle", file: "embedder_exp_detallada.html", label: "embedder.py", code: true, base: "embedder.html" },
  { group: "Python en detalle", file: "db_exp_detallada.html", label: "db.py", code: true, base: "db.html" },
  { group: "Python en detalle", file: "indexer_exp_detallada.html", label: "indexer.py", code: true, base: "indexer.html" },
  { group: "Python en detalle", file: "app_exp_detallada.html", label: "app.py", code: true, base: "app.html" },
  { group: "Python en detalle", file: "faces_exp_detallada.html", label: "faces.py", code: true, base: "faces.html" },
  { group: "Python en detalle", file: "people_exp_detallada.html", label: "people.py", code: true, base: "people.html" },
  { group: "Python en detalle", file: "cli_exp_detallada.html", label: "cli.py", code: true, base: "cli.html" },
  { group: "Python en detalle", file: "launcher_exp_detallada.html", label: "launcher.py", code: true, base: "launcher.html" },
  { group: "Python en detalle", file: "download_sample_photos_exp_detallada.html", label: "download_sample_photos.py", code: true, base: "download-sample-photos.html" },
  { group: "Python en detalle", file: "manual_pdf_exp_detallada.html", label: "manual_pdf.py", code: true, base: "manual-pdf.html" },
  { group: "Python en detalle", file: "readme_capturas_exp_detallada.html", label: "readme_capturas.py", code: true, base: "readme-capturas.html" },
  { group: "Python en detalle", file: "build_exe_exp_detallada.html", label: "build_exe.py", code: true, base: "build-exe.html" },
];

const here = location.pathname.split("/").pop() || "index.html";
const page = PAGES.find((p) => p.file === here);

// Menú lateral
const nav = document.querySelector("nav.side");
if (nav) {
  let html = `<a class="brand" href="index.html">Álbum de fotos<small>Todo en tu ordenador</small><small>Manual del código</small></a><div class="groups">`;
  let group = null;
  for (const p of PAGES) {
    if (p.group !== group) {
      group = p.group;
      html += `<h4>${group}</h4>`;
    }
    const label = p.code ? `<code>${p.label}</code>` : p.label;
    const current = p.file === here ? " current" : "";
    html += `<a class="item${current}" href="${p.file}">${label}</a>`;
  }
  nav.innerHTML = html + "</div>";
}

// Enlace entre la página general de un fichero y su explicación detallada
const lede = document.querySelector(".lede");
if (lede && page?.detail) {
  lede.insertAdjacentHTML(
    "afterend",
    `<div class="box py"><span class="label">Python en detalle</span><p>¿Quieres entender cada línea de Python de este fichero? Lee la <a href="${page.detail}">explicación detallada de <code>${page.label}</code></a>.</p></div>`,
  );
}
if (lede && page?.base) {
  lede.insertAdjacentHTML(
    "afterend",
    `<div class="box info"><span class="label">Antes de empezar</span><p>Esta página explica el Python línea a línea. Para saber qué papel tiene el fichero en la aplicación y las ideas de IA, mira primero la <a href="${page.base}">página general de <code>${page.label}</code></a>.</p></div>`,
  );
}

// Números de línea: <pre data-start="12" data-hl="14-16,20">
for (const pre of document.querySelectorAll("figure.code pre")) {
  const start = Number(pre.dataset.start || 1);
  const highlighted = new Set();
  for (const part of (pre.dataset.hl || "").split(",").filter(Boolean)) {
    const [a, b = a] = part.split("-").map(Number);
    for (let n = a; n <= b; n++) highlighted.add(n);
  }
  const code = pre.querySelector("code") || pre;
  const lines = code.innerHTML.replace(/^\n/, "").replace(/\n\s*$/, "").split("\n");
  code.innerHTML = lines
    .map((line, i) => {
      const n = start + i;
      return `<span class="ln${highlighted.has(n) ? " hl" : ""}" data-n="${n}">${line || " "}</span>`;
    })
    .join("");
}

// Anterior / siguiente
const index = PAGES.indexOf(page);
const main = document.querySelector("main.content");
if (main && index !== -1) {
  const prev = PAGES[index - 1];
  const next = PAGES[index + 1];
  const link = (p, cls, word) => (p ? `<a class="${cls}" href="${p.file}"><small>${word}</small>${p.label}</a>` : "");
  main.insertAdjacentHTML("beforeend", `<div class="pager">${link(prev, "prev", "← Anterior")}${link(next, "next", "Siguiente →")}</div>`);
}
