// Der Detektiv: map, walking, questioning, notebook. All case knowledge stays on the server.
const T = 24;
const $ = (id) => document.getElementById(id);
const cv = $("map"), ctx = cv.getContext("2d");
let S = null, W = null, me = { x: 0, y: 0 }, talking = null, route = [], after = null, shown = new Set();

async function api(path, body) {
  const r = await fetch("/api/" + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
  return r.json();
}

// ---------- map
const solidAt = (x, y) => {
  if (x < 0 || y < 0 || x >= W.w || y >= W.h) return true;
  const t = W.tiles[y][x];
  if (t === "#" || t === "=" || t === " ") return true;
  return W.objects.some(o => o.x === x && o.y === y) || W.people.some(p => p.x === x && p.y === y);
};
const thingAt = (x, y) => W.objects.find(o => o.x === x && o.y === y) || W.people.find(p => p.x === x && p.y === y);
const isPerson = (t) => W.people.includes(t);
const near = () => [[0, -1], [1, 0], [0, 1], [-1, 0]].map(([dx, dy]) => thingAt(me.x + dx, me.y + dy)).filter(Boolean);

function draw() {
  for (let y = 0; y < W.h; y++) for (let x = 0; x < W.w; x++) {
    const t = W.tiles[y][x], px = x * T, py = y * T;
    if (t === " ") { ctx.fillStyle = "#0e0c0a"; ctx.fillRect(px, py, T, T); continue; }
    if (t === "#") { ctx.fillStyle = "#3b322a"; ctx.fillRect(px, py, T, T); ctx.fillStyle = "#4b4136"; ctx.fillRect(px, py, T, 5); continue; }
    if (t === ",") { ctx.fillStyle = (x * 7 + y * 13) % 5 ? "#5f7a4a" : "#587245"; ctx.fillRect(px, py, T, T); continue; }
    if (t === ".") { ctx.fillStyle = (x + y) % 2 ? "#c9b48a" : "#c2ad83"; ctx.fillRect(px, py, T, T); continue; }
    if (t === "+") { ctx.fillStyle = "#c9b48a"; ctx.fillRect(px, py, T, T); ctx.fillStyle = "#8a5a2b"; ctx.fillRect(px + 3, py + 3, T - 6, T - 6); continue; }
    if (t === "=") { ctx.fillStyle = "#3b322a"; ctx.fillRect(px, py, T, T); ctx.fillStyle = "#9fd3ea"; ctx.fillRect(px + 2, py + 8, T - 4, 8); }
  }
  ctx.font = "13px Georgia"; ctx.textAlign = "center"; ctx.fillStyle = "rgba(40,30,20,.45)";
  for (const a of W.areas) ctx.fillText(a.name, (a.rect[0] + a.rect[2] / 2) * T, a.rect[1] * T + 16);
  for (const o of W.objects) {
    const px = o.x * T, py = o.y * T;
    ctx.fillStyle = "#6b4a2c"; ctx.fillRect(px + 3, py + 5, T - 6, T - 8);
    ctx.fillStyle = "#8a6238"; ctx.fillRect(px + 3, py + 5, T - 6, 4);
    if (shown.has(o.id)) { ctx.fillStyle = "#d9a441"; ctx.fillRect(px + T - 9, py + 3, 5, 5); }
  }
  const tint = ["#7c3f58", "#3f6a7c", "#7c6a3f", "#4f7c3f", "#5a4f7c", "#7c4f3f"];
  W.people.forEach((p, i) => {
    const cx = p.x * T + T / 2, cy = p.y * T + T / 2;
    ctx.fillStyle = tint[i % tint.length]; ctx.beginPath(); ctx.arc(cx, cy + 2, 9, 0, 7); ctx.fill();
    ctx.fillStyle = "#e8cfa8"; ctx.beginPath(); ctx.arc(cx, cy - 5, 5, 0, 7); ctx.fill();
    ctx.fillStyle = "#1b1713"; ctx.font = "11px system-ui"; ctx.fillText((S.people.find(q => q.id === p.id) || {}).short || p.name.split(" ").pop(), cx, p.y * T - 3);
  });
  const cx = me.x * T + T / 2, cy = me.y * T + T / 2;
  ctx.fillStyle = "#2b2622"; ctx.beginPath(); ctx.arc(cx, cy + 2, 9, 0, 7); ctx.fill();
  ctx.fillStyle = "#e8cfa8"; ctx.beginPath(); ctx.arc(cx, cy - 4, 5, 0, 7); ctx.fill();
  ctx.fillStyle = "#15120f"; ctx.fillRect(cx - 9, cy - 9, 18, 3); ctx.fillRect(cx - 5, cy - 14, 10, 6);
  const n = near();
  $("hint").textContent = talking ? "" : n.length
    ? "E: " + n.map(t => isPerson(t) ? "mit " + t.name + " sprechen" : t.name + " untersuchen").join(" · ")
    : "Pfeiltasten oder WASD: gehen · Klick: dorthin gehen · E: untersuchen oder ansprechen";
}

function pathTo(tx, ty) {             // breadth-first; the goal itself may be a thing (stop next to it)
  const key = (x, y) => x + "," + y, prev = new Map([[key(me.x, me.y), null]]), q = [[me.x, me.y]];
  const goalSolid = solidAt(tx, ty);
  while (q.length) {
    const [x, y] = q.shift();
    if ((!goalSolid && x === tx && y === ty) || (goalSolid && Math.abs(x - tx) + Math.abs(y - ty) === 1)) {
      const out = []; let k = key(x, y);
      while (prev.get(k)) { const [a, b] = k.split(",").map(Number); out.unshift([a, b]); k = prev.get(k); }
      return out;
    }
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      const nx = x + dx, ny = y + dy;
      if (!solidAt(nx, ny) && !prev.has(key(nx, ny))) { prev.set(key(nx, ny), key(x, y)); q.push([nx, ny]); }
    }
  }
  return null;
}
function step(dx, dy) { if (!talking && !solidAt(me.x + dx, me.y + dy)) { me.x += dx; me.y += dy; draw(); } }
setInterval(() => {
  if (talking || !route.length) return;
  const [x, y] = route.shift(); me.x = x; me.y = y; draw();
  if (!route.length && after) { const f = after; after = null; f(); }
}, 70);
function walkTo(tx, ty, then) { const p = pathTo(tx, ty); if (p) { route = p; after = then || null; if (!p.length && then) { after = null; then(); } } return !!p; }

// ---------- notebook
function addNotes(list) {
  for (const n of list) {
    const li = document.createElement("li"); li.textContent = n.text; li.className = "new"; li.dataset.id = n.id; $("notes").appendChild(li);
    S.notes.push(n);
  }
  $("count").textContent = "(" + S.notes.length + ")";
  $("gained").textContent = list.length ? "Neu im Notizbuch: " + list.length + (list.length === 1 ? " Eintrag" : " Einträge") : "";
  if (list.length) $("notes").lastChild.scrollIntoView({ block: "nearest" });
}

// ---------- examine and talk
function openDialog(name, text, person) {
  talking = person || "object"; route = [];
  $("speaker").textContent = name; $("speech").textContent = text; $("gained").textContent = "";
  $("ask").hidden = !person; $("dialog-tools").firstElementChild.hidden = !person; $("btn-show").hidden = !person; $("btn-topics").hidden = !person;
  $("topics").innerHTML = ""; $("dialog").hidden = false;
  if (person) {
    $("show-clue").innerHTML = S.notes.length ? S.notes.map(n => `<option value="${n.id}">${n.text.slice(0, 70)}${n.text.length > 70 ? "…" : ""}</option>`).join("") : "<option value=''>(Notizbuch ist leer)</option>";
    if (!S.llm.ok) loadTopics(); else $("question").focus();
  }
  draw();
}
function closeDialog() { talking = null; $("dialog").hidden = true; document.querySelectorAll("#notes li.new").forEach(li => li.classList.remove("new")); draw(); }
async function interact(t) {
  if (!t) return;
  if (isPerson(t)) { const r = await api("talk", { person: t.id }); openDialog(t.name, r.say, t.id); }
  else { const r = await api("examine", { object: t.id }); shown.add(t.id); openDialog(t.name, r.text); addNotes(r.new); }
}
async function loadTopics() {
  const r = await api("topics", { person: talking });
  $("topics").innerHTML = "";
  for (const t of r.topics) {
    const b = document.createElement("button"); b.type = "button"; b.textContent = t.label;
    b.onclick = async () => { const a = await api("ask_topic", { person: talking, topic: t.id }); $("speech").textContent = a.say; addNotes(a.new); };
    $("topics").appendChild(b);
  }
}
$("ask").onsubmit = async (e) => {
  e.preventDefault();
  const q = $("question").value.trim(); if (!q || !talking) return;
  $("speech").textContent = "…"; $("question").value = "";
  const a = await api("ask", { person: talking, question: q });
  $("speech").textContent = a.say; addNotes(a.new);
  if (a.llm_error) $("gained").textContent = "Das Sprachmodell hat nicht geantwortet. Nutzen Sie die Themenhilfe.";
};
$("btn-show").onclick = async () => {
  const c = $("show-clue").value; if (!c) return;
  const a = await api("present", { person: talking, clue: c }); $("speech").textContent = a.say; addNotes(a.new);
};
$("btn-topics").onclick = loadTopics;
$("btn-close").onclick = closeDialog;

// ---------- accuse, intro
function card(html) { $("card").innerHTML = html; $("overlay").hidden = false; }
$("btn-accuse").onclick = () => {
  const opt = (l) => l.map(o => `<option value="${o.id}">${o.name}</option>`).join("");
  card(`<h2>Anklage</h2><p>Eine Anklage braucht je zwei Belege im Notizbuch für Täter, Tatwaffe und Motiv.</p>
    <label>Wer war es?</label><select id="a-who">${opt(S.people.filter(p => p.suspect))}</select>
    <label>Womit?</label><select id="a-weapon">${opt(S.options.weapons)}</select>
    <label>Warum?</label><select id="a-motive">${opt(S.options.motives)}</select>
    <div class="row"><button id="a-go">Anklagen</button><button id="a-no" class="quiet">Zurück</button></div><p id="a-out"></p>`);
  $("a-no").onclick = () => $("overlay").hidden = true;
  $("a-go").onclick = async () => {
    const r = await api("accuse", { culprit: $("a-who").value, weapon: $("a-weapon").value, motive: $("a-motive").value });
    if (r.won) card(`<h2>Fall gelöst</h2><p>${r.story}</p><div class="row"><button onclick="begin()">Noch einmal</button></div>`);
    else $("a-out").textContent = r.enough_proof ? "Das hält vor Gericht nicht stand. Etwas an dieser Anklage stimmt nicht."
      : `Zu wenig Belege (Täter ${r.proof.culprit}, Waffe ${r.proof.weapon}, Motiv ${r.proof.motive}). Ermitteln Sie weiter.`;
  };
};
$("btn-restart").onclick = () => begin();

async function begin(caseId) {
  S = await api("start", { case: caseId });
  W = S.world; me = { x: W.start.x, y: W.start.y }; talking = null; route = []; shown = new Set();
  cv.width = W.w * T; cv.height = W.h * T; $("stage").style.width = cv.width + 2 + "px";
  $("title").textContent = S.title; document.title = S.title;
  $("model").textContent = S.llm.ok ? "Sprachmodell: " + S.llm.model : "ohne Sprachmodell: Themenknöpfe";
  $("model").className = "pill" + (S.llm.ok ? " on" : "");
  $("notes").innerHTML = ""; $("count").textContent = "(0)"; $("dialog").hidden = true;
  const others = S.cases.filter(c => c !== S.case_id).map(c => `<button class="quiet" onclick="begin('${c}')">${c}</button>`).join(" ");
  card(`<h2>${S.title}</h2><p>${S.intro}</p>
    <p><kbd>Pfeile</kbd> / <kbd>WASD</kbd> gehen · <kbd>Klick</kbd> dorthin gehen · <kbd>E</kbd> untersuchen oder ansprechen · <kbd>Esc</kbd> schließen</p>
    <p>${S.llm.ok ? "Stellen Sie Ihre Fragen in eigenen Worten." : "Kein Sprachmodell erreichbar: Sie wählen Fragen aus Themenknöpfen."}</p>
    <div class="row"><button onclick="document.getElementById('overlay').hidden = true">Ermittlung beginnen</button>${others ? "<span>Anderer Fall: " + others + "</span>" : ""}</div>`);
  draw();
}

window.addEventListener("keydown", (e) => {
  if (!$("overlay").hidden) return;
  if (e.key === "Escape") { if (talking) closeDialog(); return; }
  if (talking || e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
  const k = e.key.toLowerCase(), mv = { arrowup: [0, -1], w: [0, -1], arrowdown: [0, 1], s: [0, 1], arrowleft: [-1, 0], a: [-1, 0], arrowright: [1, 0], d: [1, 0] }[k];
  if (mv) { e.preventDefault(); route = []; step(mv[0], mv[1]); }
  else if (k === "e" || k === " " || k === "enter") { e.preventDefault(); interact(near()[0]); }
});
cv.addEventListener("click", (e) => {
  if (talking) return;
  const r = cv.getBoundingClientRect(), x = Math.floor((e.clientX - r.left) * cv.width / r.width / T), y = Math.floor((e.clientY - r.top) * cv.height / r.height / T);
  const t = thingAt(x, y);
  walkTo(x, y, t ? () => interact(t) : null);
});

// ---------- self-test: open /?autotest=1, result lands in the page title
async function autotest() {
  const wait = (ms) => new Promise(r => setTimeout(r, ms)), fail = (m) => { document.title = "AUTOTEST FAIL " + m; throw new Error(m); };
  await wait(300); $("overlay").hidden = true;
  const clickThing = async (id) => {
    const t = W.objects.find(o => o.id === id) || W.people.find(p => p.id === id); if (!t) fail("no thing " + id);
    if (!walkTo(t.x, t.y, () => interact(t))) fail("no way to " + id);
    for (let i = 0; i < 100 && !talking; i++) await wait(100);
    if (!talking) fail("did not arrive at " + id);
  };
  for (const o of W.objects) { await clickThing(o.id); closeDialog(); }
  if (!S.notes.length) fail("no notes after examining everything");
  const n0 = S.notes.length, p = W.people[0];
  await clickThing(p.id);
  const topics = (await api("topics", { person: p.id })).topics;
  for (const t of topics) addNotes((await api("ask_topic", { person: p.id, topic: t.id })).new);
  closeDialog();
  if (S.notes.length <= n0) fail("asking gave no notes");
  $("btn-accuse").click(); $("a-go").click(); await wait(400);
  if (!($("a-out") ? $("a-out").textContent : $("card").textContent)) fail("accusation gave no answer");
  $("overlay").hidden = true;
  document.title = "AUTOTEST PASS notes=" + S.notes.length + " objects=" + W.objects.length;
}
begin().then(() => {
  if (location.search.includes("autotest")) return autotest();
  const go = new URLSearchParams(location.search).get("goto");      // /?goto=<object or person id>: skip the intro, walk there
  const t = go && (W.objects.find(o => o.id === go) || W.people.find(p => p.id === go));
  if (t) { $("overlay").hidden = true; walkTo(t.x, t.y, () => interact(t)); }
});
