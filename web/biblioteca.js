const api = "/api/v1";
const form = document.querySelector("#formulario");
const list = document.querySelector("#biblioteca");
const message = document.querySelector("#mensaje");
const health = document.querySelector("#diagnostico");
const healthButton = document.querySelector("#comprobar");
const selectedDocuments = new Set();
const questionForm = document.querySelector("#preguntar");
const queryStatus = document.querySelector("#estado-consulta");
const resultPanel = document.querySelector("#resultado-consulta");
let polling;
let libraryRequest = 0;
let previewRequest = 0;
let previewDocument;
let resultDocuments = [];
let unavailableDocuments = new Set();

async function request(path, options) {
  const response = await fetch(api + path, options);
  if (response.ok) return response.json();
  const problem = await response.json().catch(() => ({}));
  throw new Error(typeof problem.detail === "string" ? problem.detail : "No se completó la operación.");
}

function element(tag, text) {
  const item = document.createElement(tag);
  item.textContent = text;
  return item;
}

function originalLink(doc, page = null) {
  const link = element("a", page ? `Abrir página ${page} del PDF` : "Abrir PDF original");
  link.href = `${api}/documents/${doc.id}/original${page ? `#page=${page}` : ""}`;
  link.target = "_blank";
  link.rel = "noopener";
  return link;
}

async function showPages(doc) {
  clearPreview();
  const token = ++previewRequest;
  previewDocument = doc.id;
  try {
    const data = await request(`/documents/${doc.id}/representation`);
    if (token !== previewRequest) return;
    const pages = data.pages.map((page) => {
      const article = element("article", "");
      article.append(element("h3", `Página física ${page.number}`), originalLink(doc, page.number));
      for (const block of page.blocks) article.append(element("p", block.text));
      if (!page.has_text) article.append(element("p", "Página sin texto seleccionable."));
      return article;
    });
    document.querySelector("#nombre").textContent = doc.nombre;
    document.querySelector("#bloques").replaceChildren(...pages);
    document.querySelector("#paginas").hidden = false;
    document.querySelector("#texto").focus();
  } catch (error) {
    if (token === previewRequest) message.textContent = error.message;
  }
}

function clearPreview() {
  document.querySelector("#paginas").hidden = true;
  document.querySelector("#nombre").textContent = "";
  document.querySelector("#bloques").replaceChildren();
}

function clearAnswer() {
  resultPanel.hidden = true;
  document.querySelector("#respuesta").textContent = "";
  document.querySelector("#citas").replaceChildren();
}

function discardUnavailable() {
  if (unavailableDocuments.has(previewDocument)) {
    previewRequest++;
    previewDocument = undefined;
    clearPreview();
  }
  if (resultDocuments.some((id) => unavailableDocuments.has(id))) {
    resultDocuments = [];
    clearAnswer();
    queryStatus.textContent = "Una fuente de esta consulta ya no está disponible.";
  }
}

function renderDocuments(documents) {
  const focusedId = list.contains(document.activeElement) ? document.activeElement.id : "";
  const ready = new Set(documents.filter((doc) => doc.estado === "listo").map((doc) => doc.id));
  for (const id of selectedDocuments) if (!ready.has(id)) selectedDocuments.delete(id);
  const available = new Set(documents.filter((doc) =>
    !["retirando", "error_borrado"].includes(doc.estado)).map((doc) => doc.id));
  unavailableDocuments = new Set([...resultDocuments, previewDocument].filter((id) => id && !available.has(id)));
  discardUnavailable();
  const labels = {
    en_cola: "En cola", procesando: "Extrayendo texto", extraido: "Texto extraído",
    indice_en_cola: "Indexación en cola", indexando: "Indexando", listo: "Listo para buscar",
    error: "Error", retirando: "Eliminando documento", error_borrado: "Borrado incompleto",
  };
  list.replaceChildren(...documents.map((doc) => {
    const item = element("li", "");
    const omitted = doc.paginas_sin_texto.length
      ? `. Págs. sin texto: ${doc.paginas_sin_texto.join(", ")}` : "";
    const count = doc.paginas ? ` · ${doc.paginas} pág.` : "";
    const title = element("strong", doc.nombre);
    if (ready.has(doc.id)) {
      const checkbox = document.createElement("input");
      checkbox.id = `seleccion-${doc.id}`;
      checkbox.type = "checkbox";
      checkbox.checked = selectedDocuments.has(doc.id);
      checkbox.addEventListener("change", () => {
        if (checkbox.checked) selectedDocuments.add(doc.id);
        else selectedDocuments.delete(doc.id);
      });
      const label = document.createElement("label");
      label.className = "document-selector";
      label.append(checkbox, title);
      item.append(label);
    } else {
      item.append(title);
    }
    item.append(element("p", doc.error ?? (labels[doc.estado] + count + omitted)));
    if (doc.paginas && available.has(doc.id)) {
      const preview = element("button", "Ver texto por página");
      preview.id = `texto-${doc.id}`;
      preview.type = "button";
      preview.className = "secondary";
      preview.addEventListener("click", () => showPages(doc));
      const original = originalLink(doc);
      original.id = `original-${doc.id}`;
      item.append(preview, original);
    }
    if (["extraido", "listo"].includes(doc.estado)) {
      const index = element("button", doc.estado === "listo" ? "Volver a indexar" : "Indexar para búsqueda");
      index.id = `indice-${doc.id}`;
      index.type = "button";
      index.className = "secondary index-action";
      index.addEventListener("click", () => indexDocument(doc.id, index));
      item.append(index);
    }
    if (doc.error) {
      const retry = element("button", doc.estado === "error_borrado" ? "Reintentar borrado" : "Reintentar");
      retry.id = `reintento-${doc.id}`;
      retry.type = "button";
      retry.className = "secondary index-action";
      retry.addEventListener("click", () => changeDocument(doc.id, "/retry", "POST", retry));
      item.append(retry);
    }
    if (available.has(doc.id)) {
      const remove = element("button", "Eliminar");
      remove.setAttribute("aria-label", `Eliminar ${doc.nombre}`);
      remove.type = "button";
      remove.className = "secondary index-action danger";
      remove.addEventListener("click", () => {
        if (window.confirm(`¿Eliminar «${doc.nombre}» y su índice?`)) {
          changeDocument(doc.id, "", "DELETE", remove);
        }
      });
      item.append(remove);
    }
    return item;
  }));
  if (focusedId) document.getElementById(focusedId)?.focus();
  document.querySelector("#vacio").hidden = documents.length > 0;
}

async function changeDocument(id, suffix, method, button) {
  button.disabled = true;
  try {
    await request(`/documents/${id}${suffix}`, {method});
    if (method === "DELETE") {
      unavailableDocuments.add(id);
      discardUnavailable();
      message.textContent = "Borrado solicitado.";
    } else {
      message.textContent = "Reintento solicitado.";
    }
    await refresh();
  } catch (error) {
    message.textContent = error.message;
    button.disabled = false;
  }
}

async function indexDocument(id, button) {
  button.disabled = true;
  try {
    await request(`/documents/${id}/index`, { method: "POST" });
    message.textContent = "Documento enviado a indexación.";
    await refresh();
  } catch (error) {
    message.textContent = error.message;
    button.disabled = false;
  }
}

async function refresh() {
  clearTimeout(polling);
  const token = ++libraryRequest;
  try {
    const documents = await request("/documents");
    if (token !== libraryRequest) return;
    renderDocuments(documents);
    if (documents.some(({ estado }) =>
      ["en_cola", "procesando", "indice_en_cola", "indexando", "retirando"].includes(estado))) {
      polling = setTimeout(refresh, 750);
    }
  } catch (error) {
    if (token === libraryRequest) message.textContent = error.message;
  }
}

async function diagnose() {
  healthButton.disabled = true;
  try {
    const result = await request("/health");
    const missing = result.ollama.modelos_faltantes;
    health.textContent = missing?.length
      ? `${result.ollama.mensaje} Faltan ${missing.join(", ")}.` : result.ollama.mensaje;
    if (result.sqlite.estado !== "disponible") health.textContent = result.sqlite.mensaje;
  } catch (error) {
    health.textContent = error.message;
  } finally {
    healthButton.disabled = false;
  }
}

function renderAnswer(result) {
  const titles = {
    respuesta: "Respuesta", insuficiente: "Evidencia insuficiente", conflicto: "Conflicto entre fuentes",
  };
  document.querySelector("#titulo-respuesta").textContent = titles[result.estado];
  document.querySelector("#respuesta").textContent = result.respuesta;
  document.querySelector("#citas").replaceChildren(...result.citas.map((citation) => {
    const item = document.createElement("li");
    const link = originalLink({ id: citation.documento_id }, citation.pagina);
    item.append(element("strong", `[${citation.id}] ${citation.nombre}`),
      element("q", citation.texto), link);
    return item;
  }));
  resultPanel.hidden = false;
}

questionForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = document.querySelector("#pregunta").value.trim();
  if (!selectedDocuments.size || !question) {
    queryStatus.textContent = "Selecciona al menos un documento listo y escribe una pregunta.";
    return;
  }
  const submit = questionForm.querySelector("button");
  submit.disabled = true;
  clearAnswer();
  const scope = [...selectedDocuments];
  resultDocuments = scope;
  queryStatus.textContent = "Enviando consulta…";
  try {
    const job = await request("/queries", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pregunta: question, documentos: scope }),
    });
    while (true) {
      const state = await request(`/queries/${job.consulta_id}`);
      if (resultDocuments !== scope) break;
      if (state.estado === "finalizada") {
        renderAnswer(state.resultado);
        queryStatus.textContent = "Consulta completada.";
        break;
      }
      if (state.estado === "fallida") throw new Error(state.error.mensaje);
      queryStatus.textContent = state.estado === "en_cola" ? "Consulta en cola…" : "Consultando documentos…";
      await new Promise((resolve) => setTimeout(resolve, 900));
    }
  } catch (error) {
    if (resultDocuments === scope) queryStatus.textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const submit = form.querySelector("button");
  submit.disabled = true;
  message.textContent = "Guardando el PDF…";
  try {
    await request("/documents", { method: "POST", body: new FormData(form) });
    form.reset();
    message.textContent = "Documento recibido.";
    await refresh();
  } catch (error) {
    message.textContent = error.message;
  } finally {
    submit.disabled = false;
  }
});
healthButton.addEventListener("click", diagnose);
refresh();
diagnose();
