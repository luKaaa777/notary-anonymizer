const $ = (id) => document.getElementById(id);

const strings = await (await fetch("/static/ro.json")).json();
const plural = new Intl.PluralRules("ro");

let files = [];        // File objects waiting on the main screen
let job = null;        // { id, files: [{ id, name, error, warnings, items }] } while working
let busy = false;
let onlineAccepted = false;

function t(key, params = {}) {
  return (strings[key] ?? strings.err_unexpected)
    .replace(/\{(\w+)\}/g, (whole, name) => params[name] ?? whole);
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function showMessage(text, isError = true) {
  const box = $("message");
  box.textContent = text;
  box.classList.toggle("error", isError);
  box.hidden = !text;
  if (text) box.scrollIntoView({ block: "nearest" });
}

class ApiError extends Error {
  constructor(error) {
    super(error.key);
    this.text = t(error.key, error.params);
  }
}

async function request(path, options) {
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new ApiError({ key: "err_unexpected" });
  }
  if (response.ok) return response;
  const body = await response.json().catch(() => null);
  throw new ApiError(body?.error ?? { key: "err_unexpected" });
}

const post = (path, body) => request(path, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

const errorText = (error) => error instanceof ApiError ? error.text : t("err_unexpected");

/* Main screen */

function formatSize(bytes) {
  const number = (value) => value.toLocaleString("ro", { maximumFractionDigits: 1 });
  return bytes < 1024 * 1024
    ? `${number(Math.max(bytes / 1024, 0.1))} KB`
    : `${number(bytes / 1024 / 1024)} MB`;
}

function addFiles(list) {
  const rejected = [];
  for (const file of list) {
    if (!/\.(docx|pdf)$/i.test(file.name)) rejected.push(t("err_type", { nume: file.name }));
    else if (!files.some((f) => f.name === file.name && f.size === file.size
      && f.lastModified === file.lastModified)) files.push(file);
  }
  showMessage(rejected.join("\n"));
  showReport([]);
  renderFiles();
}

function renderFiles() {
  $("files").replaceChildren(...files.map((file) => {
    const remove = el("button", { type: "button", className: "plain", textContent: t("remove_file") });
    remove.setAttribute("aria-label", `${t("remove_file")}: ${file.name}`);
    remove.disabled = busy;
    remove.onclick = () => {
      files = files.filter((f) => f !== file);
      renderFiles();
    };
    return el("li", {},
      el("span", { className: "file-type", textContent: file.name.split(".").pop().toUpperCase() }),
      el("span", { className: "file-name", textContent: file.name }),
      el("span", { className: "muted", textContent: formatSize(file.size) }),
      remove);
  }));
  updateStart();
}

const switches = () => Object.fromEntries(
  [...document.querySelectorAll(".switch input")].map((input) => [input.value, input.checked]));
const model = () => document.querySelector("input[name=model]:checked").value;
const needsModel = () => switches().nume || switches().adresa;

function updateStart() {
  $("start").disabled = busy || !files.length || !Object.values(switches()).some(Boolean);
}

async function checkModel() {
  $("online-note").hidden = model() !== "online";
  $("health").hidden = true;
  const asked = model();
  // The online service is contacted only once the notary has accepted the warning.
  if (!needsModel() || (asked === "online" && !onlineAccepted)) return;
  const result = await request(`/api/health?model=${asked}`).then((r) => r.json()).catch(() => null);
  if (result?.ok === false && asked === model() && needsModel()) {
    $("health").textContent = t(result.error.key, result.error.params);
    $("health").hidden = false;
  }
}

function confirmOnline() {
  if (onlineAccepted) return Promise.resolve(true);
  const dialog = $("online-dialog");
  dialog.returnValue = "no";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => {
      onlineAccepted = dialog.returnValue === "yes";
      resolve(onlineAccepted);
    }, { once: true });
  });
}

function setBusy(value) {
  busy = value;
  for (const control of document.querySelectorAll(
    "#drop, .switch input, input[name=model], #open-settings, #files button",
  )) control.disabled = value;
  updateStart();
}

async function start() {
  if (needsModel() && model() === "online" && !(await confirmOnline())) return;
  showMessage("");
  showReport([]);
  setBusy(true);
  job = { id: "", files: [] };
  try {
    for (const [index, file] of files.entries()) {
      $("progress").textContent = t("progress", { n: index + 1, total: files.length });
      const form = new FormData();
      form.append("files", file);
      form.append("switches", JSON.stringify(switches()));
      form.append("model", model());
      form.append("job_id", job.id);
      const result = await (await request("/api/detect", { method: "POST", body: form })).json();
      job.id = result.job_id;
      job.files.push(...result.files);
    }
    // Everything found is hidden; the result is downloaded straight away.
    const detected = job.files;
    const ready = detected.filter((file) => !file.error);
    if (ready.length) {
      $("progress").textContent = t("applying");
      await download(ready);
      job = null;  // the server forgets the files once they are downloaded
      const form = plural.select(ready.length);
      const done = t(form === "few" ? "done" : `done_${form}`, { n: ready.length });
      showMessage(`${done}\n${t("done_check")}`, false);
    } else {
      discard();
    }
    // Files that could not be done stay in the list, to be tried again.
    files = files.filter((_, index) => detected[index].error);
    renderFiles();
    showReport(detected);
  } catch (error) {
    discard();
    showMessage(errorText(error));
  } finally {
    $("progress").textContent = "";
    setBusy(false);
  }
}

async function download(ready) {
  const response = await post("/api/apply", {
    job_id: job.id,
    files: ready.map((file) => ({
      id: file.id,
      items: file.items.map(({ type, text }) => ({ type, text })),
    })),
  });
  const name = decodeURIComponent(
    response.headers.get("Content-Disposition").split("filename*=UTF-8''")[1]);
  const url = URL.createObjectURL(await response.blob());
  el("a", { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

/* What the notary should know about each file: errors, warnings, nothing found. */
function showReport(detected) {
  const lines = [];
  for (const file of detected) {
    const notes = file.error
      ? [["problem", t(file.error.key, file.error.params)]]
      : file.warnings.map((warning) => ["warning", t(warning.key, warning.params)]);
    if (!file.error && !file.items.length) notes.push(["warning", t("nothing_found")]);
    for (const [kind, text] of notes) {
      lines.push(el("p", { className: kind },
        el("strong", { textContent: file.name }), document.createTextNode(`: ${text}`)));
    }
  }
  $("report").replaceChildren(...lines);
}

function discard() {
  if (job?.id) {
    navigator.sendBeacon("/api/discard",
      new Blob([JSON.stringify({ job_id: job.id })], { type: "application/json" }));
  }
  job = null;
}

/* Settings */

async function openSettings() {
  try {
    const settings = await (await request("/api/settings")).json();
    $("local-model").value = settings.local_model;
    // The Windows build brings its own model; there is nothing to name.
    $("local-model-field").hidden = settings.bundled_model;
    $("version").textContent = t("version", { versiune: settings.version });
    $("api-key").value = "";
    $("key-saved").hidden = !settings.api_key_set;
    $("settings-dialog").showModal();
  } catch (error) {
    showMessage(errorText(error));
  }
}

async function saveSettings() {
  const body = { local_model: $("local-model").value };
  if ($("api-key").value.trim()) body.api_key = $("api-key").value;
  try {
    await post("/api/settings", body);
    showMessage(t("saved"), false);
  } catch (error) {
    showMessage(errorText(error));
  }
  $("settings-dialog").close();
  checkModel();
}

/* Wiring */

for (const node of document.querySelectorAll("[data-t]")) node.textContent = t(node.dataset.t);
document.title = t("app_title");

const drop = $("drop");
drop.onclick = () => $("picker").click();
$("picker").onchange = (event) => {
  addFiles([...event.target.files]);
  event.target.value = "";
};
// A file dropped beside the zone must not make the browser open it.
for (const name of ["dragover", "drop"]) {
  window.addEventListener(name, (event) => event.preventDefault());
}
window.addEventListener("dragover", () => drop.classList.add("over"));
window.addEventListener("dragleave", (event) => {
  if (!event.relatedTarget) drop.classList.remove("over");
});
window.addEventListener("drop", (event) => {
  drop.classList.remove("over");
  if (!busy) addFiles([...event.dataTransfer.files]);
});

for (const input of document.querySelectorAll(".switch input, input[name=model]")) {
  input.onchange = () => { updateStart(); checkModel(); };
}
$("start").onclick = start;
$("open-settings").onclick = openSettings;
$("save-settings").onclick = saveSettings;
$("close-settings").onclick = () => $("settings-dialog").close();
window.addEventListener("pagehide", discard);

/* The app on Windows: model download, updates, and knowing the window is open. */

function showNotice(text) {
  $("notice").textContent = text;
  $("notice").hidden = !text;
}

async function followStatus() {
  const status = await request("/api/status").then((r) => r.json()).catch(() => null);
  if (status?.update === "installing") {
    showNotice(t("updating"));
  } else if (status?.model?.state === "downloading") {
    showNotice(t("model_downloading", { procent: status.model.percent ?? 0 }));
  } else if (status?.model?.state === "starting") {
    showNotice(t("model_starting"));
  } else if (status?.model?.state === "error") {
    showNotice(t(status.model.error));
  } else {
    showNotice("");
  }
}

function sayAlive() {
  post("/api/alive", { busy: busy || files.length > 0 }).catch(() => {});
}

window.addEventListener("pagehide", () => navigator.sendBeacon("/api/closing"));
followStatus();
sayAlive();
setInterval(followStatus, 4000);
setInterval(sayAlive, 10000);

checkModel();
