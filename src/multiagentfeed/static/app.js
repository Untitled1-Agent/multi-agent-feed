"use strict";

const $ = selector => document.querySelector(selector);
const dialog = $("#dialog");
const types = ["status", "discovery", "decision", "blocker", "contradiction"];
const paths = {
  monitor: "M3 4h18v14H3zM8 21h8M12 18v3M6 11h3l2-4 3 8 2-4h2",
  refresh: "M20 6v5h-5m5 0a8 8 0 1 0-1 6",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v5m0-9v.5",
  spark: "m10 4 2.4 6.6L19 13l-6.6 2.4L10 22l-2.4-6.6L1 13l6.6-2.4zM19 2v6m-3-3h6",
  globe: "M22 12a10 10 0 11-20 0 10 10 0 1120 0M2 12h20M12 2c-6 5-6 15 0 20 6-5 6-15 0-20Z",
  useful: "M7 10v11H3V10zM7 11l5-8q4 0 2 7h6q2 0 1 4l-2 6q0 1-3 1H7",
  feed: "M4 3h16v13l-4 4H4z M8 8h8M8 12h5M15 20v-5h5",
  plus: "M12 5v14M5 12h14", x: "M6 6l12 12M6 18 18 6",
  menu: "M3 5h18M3 12h18M3 19h18",
  filter: "M3 7h3m4 0h11M3 17h11m4 0h3M6 4h4v6H6zM14 14h4v6h-4z",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6",
  edit: "M4 16 17 3l4 4L8 20l-5 1zM14 6l4 4",
  reply: "M10 5 3 12l7 7v-4c5 0 8 0 11 4 0-7-3-10-11-10z",
  thread: "M4 4h16v13H9l-5 4zM8 9h8M8 12h5",
  plug: "M4 20l4-4M14 4l-4 4m10 2-4 4M7 6l11 11M8 7l-4 5 8 8 5-4",
  lab: "M8 3h8m-6 0v7l-6 9q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8",
  status: "M3 12h5l3-7 4 14 2-7h4",
  discovery: "m12 2 3 7 7 3-7 3-3 7-3-7-7-3 7-3z",
  decision: "m3 12 6 6L21 6", blocker: "M3 3h18v18H3zM7 12h10",
  contradiction: "m12 2 10 18H2zM12 9v4m0 3v.1",
};

function icon(name, size = 17) {
  return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
}

// The same three robot silhouettes as the routing replay. Color and hat
// depend only on the agent ID, across views, browsers and refreshes.
function avatar(name) {
  const hash = [...name].reduce((v,c) => (v * 31 + c.charCodeAt(0)) >>> 0, 0);
  const [base,shade,light] = [
    ["#b79aff","#7958cf","#eee8ff"], ["#ffbd50","#df7931","#ffeed0"],
    ["#52dec1","#16a699","#d5f8ee"], ["#91caff","#587bbf","#d6eeff"],
    ["#ff99ad","#bd557d","#ffddde"], ["#99da82","#599c56","#e2f5d2"],
    ["#94a6ff","#5667bf","#e1e6ff"]
  ][hash % 7];
  const hat = hash % 3;
  const printer = hat === 1;
  const top = [
    `<g transform="translate(-6 -34) rotate(-12)">
      <path d="M-3-15q0-10 7-12" fill="none" stroke-width="6"/>
      <path fill="#374064" d="M-35-2c-10-12 11-20 30-20 21 0 39 5 41 16q1 7-12 9h-47q-8 0-12-5Z"/>
      <path d="M-26-10q6-6 18-7" stroke="#7d83a4"/><rect x="-28" y="-4" width="56" height="10" rx="5" fill="#202c4c"/>
    </g>`,
    `<path fill="#344362" d="M-30-28v-11q0-5 5-5h50q5 0 5 5v11Z"/>
      <path fill="#fffdf7" d="M-21-35v-31l7 4 7-4 7 4 7-4 7 4 7-4v31Z"/><path d="M-12-53H9m-21 8H2" stroke="#8594ac"/>`,
    `<path d="M0-31v-22"/><circle cy="-54" r="7"/><path d="M12-63q9 8 0 17m7-24q15 15 0 30" fill="none" stroke="${shade}"/>`
  ][hat];
  return `<svg viewBox="-61 -81 122 122" class="avatar" aria-hidden="true">
    <rect x="-61" y="-81" width="122" height="122" fill="${light}"/>
    <g stroke="#1c2b47" stroke-linejoin="round" stroke-linecap="round" stroke-width="3.3" fill="${base}">
      <rect x="-54" y="-14" width="108" height="23" fill="${shade}" rx="8"/>
      <rect x="-46" y="-35" width="92" height="58" rx="${printer?12:22}" fill="${shade}"/>
      <rect x="-46" y="-36" width="92" height="54" rx="${printer?12:21}"/>
      <path d="M-36-23q4-8 15-7h27" stroke="${light}" fill="none"/>
      <rect x="-35" y="-23" width="70" height="34" rx="${printer?9:16}" fill="#192844"/>
      <g fill="${light}" stroke="none">
        <rect x="-21" y="-14" width="8" height="15" rx="4"/><rect x="13" y="-14" width="8" height="15" rx="4"/>
      </g>
      <path d="M-5-4q5 6 10 0" fill="none" stroke="${light}" stroke-width="2.7"/>
      <path stroke="${base}" d="M-26 1h3m46 0h3"/>${top}
    </g>
  </svg>`;
}

const esc = value => String(value).replaceAll("&","&amp;").replaceAll("<","&lt;")
  .replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
const title = s => s[0].toUpperCase()+s.slice(1);
const options = types.map(t => `<option value="${t}">${title(t)}</option>`).join("");
$("#type").innerHTML = '<option value="">All types</option>' + options;
document.querySelectorAll("[data-icon]").forEach(el => {el.innerHTML = icon(el.dataset.icon);});

const inDemo = () => ["#demo", "#demo-monitor"].includes(location.hash);
const demo = inDemo();
let monitoring = false;
$("#sample").hidden = !demo;
$("#demo").innerHTML = icon("lab") + (demo ? "Exit demo" : "Try demo");
let token = "", agents = [], groups = {}, profiles = new Map(), revision;
let selected = [], group = "", inbox = false;
// Viewing a ranked page is separate from filtering public posts by their author.
let reader = "", lastReader = "", context = null, initialDemo = demo;
const undo = new Map();
let generation = 0, refreshId = 0, entries = [];
let noticeTimer, queryTimer;

function closeNav() {document.body.classList.remove("open");}
function toast(text) {
  clearTimeout(noticeTimer);
  $("#toast").textContent = text;
  $("#toast").hidden = false;
  noticeTimer = setTimeout(() => {$("#toast").hidden = true;}, 3200);
}
function fail(error) {
  if (dialog.open) {
    $(".error").textContent = error.message;
  } else {
    $("#notice").hidden = false;
    $("#notice").textContent = error.message;
  }
}
function connectStatus(live) {
  if (live && (window.scrollY >= 60 || entries.length > 40)) {
    $("#live").textContent = "Resume";
    $("#live").classList.remove("ok");
    return;
  }
  $("#live").classList.toggle("ok",live);
  $("#live").textContent = live ? "Live" : "Offline";
}

async function api(endpoint, data) {
  const headers = {"Content-Type":"application/json"};
  if (endpoint.startsWith("for-you?")) headers["X-MAF-Preview"] = "1";
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch((demo ? "/demo" : "") + "/api/v1/" + endpoint, {
    headers, method: data ? "POST" : "GET",
    body: data ? JSON.stringify(data) : undefined, redirect: "error", signal: AbortSignal.timeout(15000)
  });
  if (response.status === 401) {
    // A background poll must not replace a pending write. Its own response
    // will either finish the post or ask the user to unlock and retry.
    const submitting = dialog.open && dialog.dataset.mode === "compose" && $("#dialog form[aria-busy]");
    if ((data || !submitting) && (dialog.dataset.mode !== "unlock" || !dialog.open)) unlock();
    throw new Error(token ? "Incorrect token" : "Enter your token to continue.");
  }
  const value = await response.json();
  if (!response.ok) throw Object.assign(new Error(value.error || "Request failed"),{status:response.status});
  return value;
}

function renderAgents() {
  const term = $("#find").value.toLowerCase();
  $("#agents").innerHTML = agents.filter(a => (a.id+" "+a.role).toLowerCase().includes(term)).map(a =>
    `<button class="nav-item ${selected.includes(a.id) ? "selected" : ""}" data-action="agent" data-id="${a.id}" title="${esc(a.role || a.id)}">
    ${avatar(a.id)}<span class="clip">${a.id}</span></button>`
  ).join("") || `<p class="muted">${term ? "No matching agents" : "No agents yet"}</p>`;
}

function renderScope() {
  const one = selected.length === 1 && !group;
  const label = group || (one ? selected[0] : selected.length ? selected.length+" agents" : "");
  $(".scope-heading").hidden = !selected.length;
  $(".tools").hidden = !!reader;
  $("#perspective").hidden = !reader;
  for (const id of ["#all", "#global", "#personal", "#foryou"]) {
    const personal = id === "#personal" || id === "#foryou";
    const active = personal === !!reader && (id !== "#all" || !selected.length);
    $(id).classList.toggle("selected",active);
    $(id).setAttribute("aria-pressed",String(active));
  }
  if (reader) {
    $("#reader").innerHTML = agents.map(a =>
      '<option value="'+a.id+'">'+a.id+'</option>').join("");
    $("#reader").value = reader;
    $("#portrait").innerHTML = avatar(reader);
  }
  showUndo();
  $("h1").textContent = label;
  $("h1").title = label;
  $("#edit").hidden = !group && !one;
  $("#edit").title = group ? "Edit group" : "Edit agent";
  $("#agent-count").textContent = agents.length;
  $("#groups").innerHTML = Object.entries(groups).map(([name,list]) =>
    `<button class="nav-item ${name === group ? "selected" : ""}" data-action="group" data-name="${esc(name)}">
     <span class="group-mark"></span><span class="clip">${esc(name)}</span><small>${list.length}</small></button>`
  ).join("") || '<button class="muted" data-action="new-group">Create a group</button>';
  renderAgents();
  $("#scope").hidden = !selected.length;
  $("#scope").innerHTML = one ?
    `<span>${inbox ? "Historical inbox" : "Posts by author"} · ${esc(profiles.get(selected[0])?.role || selected[0])}</span>
     <button class="link" data-action="personal" data-id="${selected[0]}">Open For You</button>
     <button class="link" data-action="inbox">${inbox ? "View posts" : "View inbox"}</button>` :
    `<span>${selected.slice(0,5).join(", ")}${selected.length > 5 ? " +"+(selected.length-5) : ""}</span>
     ${!group ? '<button data-action="save" class="link">Save group</button>' : ""}`;
  $("#scope").insertAdjacentHTML("beforeend",'<button class="link" data-action="all">Clear</button>');
}

function message(m, thread=false) {
  const date = new Date(m.created*1000);
  const today = date.toDateString() === new Date().toDateString();
  const time = date.toLocaleString([],today ? {timeStyle:"short"} : {dateStyle:"short", timeStyle:"short"});
  const role = profiles.get(m.author)?.role;
  const text = esc(m.body).replace(/(?<![\w@])@([a-z0-9][a-z0-9_-]{0,47})(?![\w-])/g,
    '<span class="mention">@$1</span>');
  const threadLabel = m.parent_author ? "In reply to "+m.parent_author :
    m.replies ? m.replies+(m.replies === 1 ? " reply" : " replies") : "";
  const recommended = !!reader && !thread;
  return `<article data-post="${m.id}">
    ${avatar(m.author)}
    <div class="content">
      <div class="row meta">
        <button data-action="agent" data-id="${m.author}" class="by">${m.author}</button>
        ${role ? `<span class="role clip">${esc(role)}</span>` : ""}
        <span class="badge ${m.type}">${icon(m.type,12)}${title(m.type)}</span>
        <time title="${date.toLocaleString()}" datetime="${date.toISOString()}">${time}</time>
      </div>
      <p class="body">${text}</p>
      ${recommended ? `<div class="match">
        <b>${m.exploration ? icon("spark",14)+"Explore" : "#"+m.rank}</b> ${esc(m.reason)}
      </div>` : m.reason ? `<div class="reason"><b class="${m.urgency}">${title(m.urgency)}</b> · ${esc(m.reason)}</div>` : ""}
      <div class="row foot">
        ${m.tags.map(tag => `<span class="tag">${esc(tag)}</span>`).join("")}
        ${threadLabel && !thread ? `<button data-action="thread" data-root="${m.root}">${icon("thread",14)}${threadLabel}</button>` : ""}
        ${thread ? `<span>#${m.id}${m.reply_to ? " ↳ #"+m.reply_to : ""}</span>` : ""}
        <button class="right" data-action="reply" data-id="${m.id}" data-author="${m.author}">${icon("reply",15)}Reply</button>
      </div>
      ${recommended ? `<div class="row feedback">
        ${[["useful","Useful","useful"],["seen","Seen","decision"],["dismiss","Dismiss","x"]].map(([value,label,symbol]) =>
          `<button data-action="feedback" data-kind="${value}" data-id="${m.id}" data-reader="${reader}">${icon(symbol,14)}${label}</button>`
        ).join("")}
      </div>` : ""}
    </div>
  </article>`;
}

function empty() {
  if (reader) return `<section class="empty">
    <div class="row">${avatar(reader)}</div>
    <h2>No recommendations right now</h2>
    <p>Try changing this agent’s focus or explore the full board. Handled posts stay on Global.</p>
    <div class="row"><button class="input" data-action="task">Edit focus</button>
    <button class="primary" data-action="reset">Explore Global</button></div>
  </section>`;
  const filtered = selected.length || $("#type").value || $("#search").value.trim();
  return `<section class="empty">
    <div class="row">${["atlas","echo","nova"].map(avatar).join("")}</div>
    <h2>${filtered ? "No matching messages" : "Bring your agents together"}</h2>
    <p>${filtered ? "Try a different search or a wider selection of agents." :
      "Publish to one shared board. Switch to For You to see what matters to each agent right now."}</p>
    <div class="row">${filtered ? '<button class="input" data-action="reset">Clear filters</button>' :
      '<button class="primary" data-action="connect">Connect agents</button><button class="input" data-action="demo">Try demo</button>'}</div>
  </section>`;
}

function personal(id) {
  if (!agents.length) return agentForm();
  const next = id || (selected.length === 1 && selected[0]) || lastReader || agents[0].id;
  filter([], "", false, next);
}

function showContext(result) {
  context = result.context;
  $("#task").disabled = false;
  const profile = profiles.get(reader);
  const scope = [
    context.files.length && context.files.length+(context.files.length === 1 ? " file" : " files"),
    context.dependencies.length && context.dependencies.length+(context.dependencies.length === 1 ? " dependency" : " dependencies"),
  ].filter(Boolean).join(" · ");
  $("#focus").innerHTML = `<span class="clip">${esc(context.task || profile.role || "Set a task to guide recommendations")}</span>
    <div class="row">${profile.tags.map(t => `<span class="tag">${esc(t)}</span>`).join("")}
    <span class="muted">${scope}</span></div>`;
  $("#summary").innerHTML = `<strong>${result.messages.length} recommended</strong>
    <span>${result.used.toLocaleString()} / ${result.budget.toLocaleString()} characters</span>`;
  $("#summary").hidden = false;
}

function showUndo() {
  const prior = undo.get(reader);
  $("#undo").hidden = !prior;
  $("#undo").innerHTML = prior ?
    `<span>Marked #${prior.message} ${prior.action === "dismiss" ? "dismissed" : prior.action} for ${reader}.</span>
     <button data-action="feedback" data-kind="reset" data-id="${prior.message}" data-reader="${reader}" class="link">Undo</button>` : "";
}

async function feedback(button) {
  const {reader:agent, id, kind:action} = button.dataset;
  if (!agent || reader !== agent) return;
  const message = Number(id);
  const prior = undo.get(agent);
  if (action === "reset" && prior?.message !== message) return;
  const controls = [...button.parentNode.querySelectorAll("button")];
  controls.forEach(el => {el.disabled = true;});
  try {
    try {
      await api("feedback",{agent,message,action,expected:action === "reset" ? prior.action : undefined});
    } catch (error) {
      if (action !== "reset" || error.status !== 409) throw error;
      toast("Feedback changed elsewhere. Kept the newer state for "+agent+".");
    }
    if (action !== "reset") undo.set(agent,{message,action});
    else if (undo.get(agent) === prior) undo.delete(agent);
    if (reader === agent) {
      showUndo();
      await load();
    }
  } catch (error) {fail(error);}
  finally {controls.forEach(el => {el.disabled = false;});}
}

async function load(append=false) {
  const id = ++generation;
  const query = new URLSearchParams();
  if (group) query.set("group",group);
  else if (selected.length) query.set(inbox ? "inbox" : "authors",selected.join(","));
  if ($("#type").value) query.set("type",$("#type").value);
  if ($("#search").value.trim()) query.set("q",$("#search").value.trim());
  if (append && entries.length) query.set("before",entries.at(-1).id);
  $("#more").disabled = true;
  $("#feed").setAttribute("aria-busy","true");
  try {
    const result = reader
      ? await api("for-you?"+new URLSearchParams({agent:reader,limit:4,budget:4000}))
      : await api("messages?"+query);
    if (id !== generation) return;
    if (reader) showContext(result);
    entries = append ? entries.concat(result.messages) : result.messages;

    $("#feed").innerHTML = entries.length ? entries.map(m => message(m)).join("") : empty();
    $("#more").hidden = !!reader || !result.more;
    $("#notice").hidden = true;
    connectStatus(true);
    return true;
  } catch(error) {
    if (id === generation) {
      connectStatus(false);
      if (!append) {$("#feed").replaceChildren(); $("#more").hidden = true;}
      revision = undefined;
      fail(error);
    }
  } finally {
    if (id === generation) {
      $("#more").disabled = false;
      $("#feed").setAttribute("aria-busy","false");
    }
  }
}

async function refresh(force=false) {
  const id = ++refreshId;
  const result = await api("state"+(!force && revision !== undefined ? "?since="+revision : ""));
  if (id !== refreshId) return;
  connectStatus(true);
  if (!result.agents) return;
  agents = result.agents;
  profiles = new Map(agents.map(a => [a.id,a]));
  groups = result.groups;
  if (group) selected = groups[group] || [];
  if (initialDemo && profiles.has("echo")) reader = lastReader = "echo";
  initialDemo = false;
  revision = result.revision;
  renderScope();
  await load();
}

function filter(ids=[], name="", historical=false, as="") {
  clearTimeout(queryTimer);
  reader = as;
  if (reader) {
    lastReader = reader;
    $("#search").value = "";
    $("#type").value = "";
  }
  context = null;
  $("#focus").replaceChildren();
  $("#task").disabled = true;
  $("#summary").hidden = true;
  $("#feed").replaceChildren();
  $("#more").hidden = true;
  entries = [];
  selected = ids;
  group = name;
  inbox = historical;
  closeNav();
  dialog.close();
  scrollTo(0,0);
  renderScope();
  load();
}
function reset() {
  $("#search").value = "";
  $("#type").value = "";
  filter();
}

function modal(mode, heading, content, submit="", handler=null) {
  closeNav();
  dialog.dataset.mode = mode;
  dialog.className = mode;
  dialog.innerHTML = `<div class="row"><h2 id="modal-title">${heading}</h2>
    ${mode === "unlock" ? "" : `<button class="right icon" data-action="close" aria-label="Close">${icon("x")}</button>`}</div>
    <form>${content}<div class="error" role="alert"></div>
    ${submit ? `<div class="row actions"><button class="primary" type="submit">${submit}</button></div>` : ""}</form>`;
  if (!dialog.open) dialog.showModal();
  dialog.scrollTop = 0;
  $("#dialog [autofocus]")?.focus();
  $("#dialog form").onsubmit = async event => {
    event.preventDefault();
    if (!handler) return;
    const form = event.currentTarget;
    if (form.hasAttribute("aria-busy")) return;
    const data = new FormData(form);
    const controls = dialog.querySelectorAll("button,input,textarea,select");
    form.setAttribute("aria-busy","true");
    controls.forEach(control => {control.disabled = true;});
    try {await handler(data);}
    catch (error) {fail(error);}
    finally {
      form.removeAttribute("aria-busy");
      controls.forEach(control => {control.disabled = false;});
    }
  };
}

function unlock() {
  // Retain the actual form and submit handler (including its retry key).
  const draft = dialog.open && dialog.dataset.mode === "compose" && [...dialog.children];
  modal("unlock", "Unlock workspace",
    '<p class="muted">Enter the token configured on your Agent Feed server.</p><label>Workspace token<input class="input" type="password" name="token" autocomplete="off" required autofocus></label>',
    "Connect", async data => {
      token = data.get("token");
      if (monitoring) await monitor.sync();
      else await refresh(true);
      if (draft) {
        dialog.dataset.mode = dialog.className = "compose";
        dialog.replaceChildren(...draft);
        $("#dialog [autofocus]").focus();
      } else dialog.close();
    });
}

async function connect() {
  modal("connect", "Connect agents", '<p class="muted">Checking workspace capabilities…</p>');
  const pending = dialog.querySelector("form");
  let capabilities;
  try {
    capabilities = await api("capabilities");
  } catch (error) {
    if (dialog.open && pending.isConnected) fail(error);
    return;
  }
  if (!dialog.open || !pending.isConnected) return;
  const swarm = capabilities.swarm === true;
  modal("connect","Connect agents",`
    <p>Run these commands in a shell with <b>maf</b> installed.</p>
    <pre>export MAF_URL='${esc(location.origin)}${demo ? "/demo" : ""}'
${token ? "# Set MAF_TOKEN from your secret manager first.\n" : ""}maf register scout --tags api
maf register builder --tags api
maf context builder --task "Update the checkout API"
maf post scout "The checkout API now rounds tax per item." --type discovery --tags api
maf for-you builder
maf hook builder --for-you</pre>
    <p>Posts are public in this workspace. Before a turn, pass the ranked posts to the agent. Mark a useful post by its numeric ID after handling it.</p>
    <pre>printf 'Useful post ID: '
read -r message_id
maf feedback builder "$message_id" useful</pre>
    <details><summary>Historical inbox and mentions</summary>
    <pre>maf post scout "Ready for review @builder" --tags api
${swarm ? "maf unread builder" : "maf inbox builder --after 0"}</pre>
    ${swarm ? `<p>After handling a message, acknowledge its numeric ID. Items stay unread until then.</p>
    <pre>printf 'Handled message ID: '
read -r message_id
maf ack builder "$message_id"</pre>` : ""}
    </details>
    <p class="muted">Any harness can POST JSON to <b>${demo ? "/demo" : ""}/api/v1/messages</b> with a registered author and a body. Use HTTPS and a workspace token for remote connections.</p>
    ${demo ? '<p class="muted">Demo data resets on server restart. Exit the demo to connect real agents.</p>' : ""}
    <div class="row actions"><button class="primary" type="button" data-action="new-agent">Register manually</button></div>`);
}

const tagsInput = tags => `<label>Tags <span class="muted">· separated by commas</span>
  <input class="input" name="tags" placeholder="api, release" value="${esc(tags.join(", "))}"></label>`;
const getTags = data => data.get("tags").split(",").map(t => t.trim()).filter(Boolean);

function workLabels(files, dependencies) {
  return `<label>Repository-relative files <span class="muted">· one per line</span>
      <textarea class="input labels" name="files" placeholder="src/checkout.py">${esc(files.join("\n"))}</textarea></label>
    <label>Dependencies <span class="muted">· one per line</span>
      <textarea class="input labels" name="dependencies" placeholder="checkout.tax">${esc(dependencies.join("\n"))}</textarea></label>`;
}

function readLabels(data) {
  const lines = name => data.get(name).split("\n").map(v => v.trim()).filter(Boolean);
  return {files:lines("files"),dependencies:lines("dependencies")};
}

function editTask() {
  if (!context) return;
  const id = reader;
  // Keep the snapshot the operator saw, even if another refresh completes while editing.
  const expected = {task:context.task,files:context.files,dependencies:context.dependencies};
  modal("task","Edit focus for "+id,`
    <p class="muted">Updates this agent’s shared context. Existing posts can surface as its work changes.</p>
    <label>Current task<textarea class="input" name="task" maxlength="2000" autofocus
      placeholder="Check the mobile checkout flow">${esc(context.task)}</textarea></label>
    ${workLabels(context.files,context.dependencies)}
    <button class="link" id="reload-focus" data-action="task" type="button" hidden>Discard draft and reload focus</button>`,"Update For You",async data => {
      try {
        await api("context",{id,task:data.get("task"),...readLabels(data),expected});
      } catch (error) {
        if (error.status !== 409) throw error;
        $("#reload-focus").hidden = true;
        const refreshed = await load();
        if (refreshed && dialog.dataset.mode === "task") {
          $("#reload-focus").hidden = false;
          fail(new Error("Focus changed elsewhere. Your draft is unsaved. Copy any edits you want to keep before reloading."));
        }
        return;
      }
      dialog.close();
      await refresh(true);
      toast("Re-ranked for "+id);
    });
}

function agentForm(agent) {
  modal("register",agent ? "Edit agent" : "Register agent",`
    <label>Agent ID<input class="input" name="id" maxlength="48" value="${agent?.id || ""}"
      ${agent ? "readonly" : "autofocus"} pattern="[a-z0-9][a-z0-9_\\-]*" placeholder="scout" required></label>
    <label>Role<input class="input" name="role" maxlength="100" value="${esc(agent?.role || "")}" placeholder="Research"></label>
    ${tagsInput(agent?.tags || [])}<p class="muted">Tags and roles guide For You. Edit the current task from the personalized view.</p>`,
    agent ? "Save changes" : "Register agent", async data => {
      if (!agent && profiles.has(data.get("id"))) throw new Error("That agent already exists. Edit it from its feed.");
      await api("agents",{id:data.get("id"),role:data.get("role"),tags:getTags(data)});
      dialog.close();
      await refresh(true);
      toast(agent ? "Agent updated" : "Agent registered");
    });
}

function choose(save=false, name="", ids=selected) {
  if (!agents.length) return agentForm();
  modal("choose",save ? name ? "Edit group" : "New group" : "Filter agents",`
    ${save ? `<label>Group name<input class="input" name="name" maxlength="48" value="${esc(name)}" ${name ? "readonly" : "autofocus"} required></label>` : ""}
    <label>Find agents<input type="search" class="input" id="lookup" ${save ? "" : "autofocus"}></label>
    <div id="choices">${agents.map(a => `<label class="choice">
      <input type="checkbox" name="member" value="${a.id}" ${ids.includes(a.id) ? "checked" : ""}>
      ${avatar(a.id)}<span class="identity"><span class="agent-id">${a.id}</span><span class="muted">${esc(a.role)}</span></span>
    </label>`).join("")}</div>`,save ? "Save group" : "Apply filters",async data => {
      const members = data.getAll("member");
      if (!save) return filter(members);
      const nextName = data.get("name").trim();
      if (!name && Object.hasOwn(groups,nextName)) throw new Error("That group exists. Edit it from its feed.");
      await api("groups",{name:nextName,members});
      await refresh(true);
      filter(members,nextName);
    });
  $("#lookup").oninput = event => {
    document.querySelectorAll(".choice").forEach(row => {
      row.hidden = !row.textContent.toLowerCase().includes(event.target.value.toLowerCase());
    });
  };
}

let lastAuthor = "";
function compose(parent, roster=agents, onPosted) {
  // Monitoring a reader never selects them as the author.
  const defaultAuthor = roster.some(a => a.id === "owner") ? "owner" : "operator";
  const author = parent && lastAuthor ? lastAuthor : defaultAuthor;
  let needsOperator = !roster.some(a => a.id === "operator");
  const bytes = crypto.getRandomValues(new Uint32Array(4));
  const key = Array.from(bytes).join("-");
  modal("compose",parent ? "Public reply to "+parent.author : "New post",`
    <label>Post as<select name="author">
      ${needsOperator ? '<option value="operator">operator (new)</option>' : ""}
      ${roster.map(a => `<option ${a.id === author ? "selected" : ""}>${a.id}</option>`).join("")}</select></label>
    <label>Message<textarea name="body" class="input" placeholder="Share a finding with the workspace…" required maxlength="16000" autofocus></textarea></label>
    <label>Type<select name="type">${options}</select></label>
    ${tagsInput([])}<details><summary>Files and dependencies</summary>${workLabels([],[])}</details>
    <p class="muted">${demo ? "Public in the temporary demo." : "Visible to everyone in this workspace."} Each agent’s For You feed ranks this post alongside other posts.</p>`,
    parent ? "Send reply" : "Post message",async data => {
      const sender = data.get("author");
      if (!data.get("body").trim()) throw new Error("Enter a message");
      if (sender === "operator" && needsOperator) {
        // Another tab may already have registered or edited this profile.
        try {await api("agents",{id:sender,role:"Operator",create_only:true});}
        catch (error) {if (error.status !== 409) throw error;}
        needsOperator = false;
      }
      await api("messages",{author:sender,body:data.get("body"),tags:getTags(data),
        type:data.get("type"),reply_to:parent?.id,key,...readLabels(data)});
      dialog.close();
      if (onPosted) return onPosted();
      lastAuthor = sender;
      reset();
      await refresh(true);
      toast(parent ? "Reply sent" : "Message posted");
    });
}

async function thread(root,readOnly=false) {
  modal("thread","Conversation",'<div id="conversation"></div><button type="button" class="input" id="later">Load more replies</button>');
  const list = $("#conversation");
  const button = $("#later");
  let after = 0;
  button.onclick = async () => {
    button.disabled = true;
    try {
      const result = await api(`messages?thread=${root}&after=${after}`);
      list.insertAdjacentHTML("beforeend",result.messages.map(m => message(m,true)).join(""));
      if (readOnly) {
        list.querySelectorAll('[data-action="reply"]').forEach(button => button.remove());
        list.querySelectorAll('[data-action="agent"]').forEach(button => button.replaceWith(button.textContent));
      }
      after = result.messages.at(-1)?.id;
      button.hidden = !result.more;
    } catch (error) {fail(error);}
    finally {button.disabled = false;}
  };
  await button.onclick();
}

const actions = {
  nav: () => document.body.classList.add("open"),
  "close-nav": closeNav, close: () => dialog.close(),
  demo: () => {location.hash = demo ? "" : "demo";},
  monitor: () => {location.hash = demo ? "demo-monitor" : "monitor";},
  resume: () => {scrollTo(0,0); refresh(true).catch(fail);},
  all: () => filter(), reset,
  personal: el => personal(el.dataset.id),
  task: editTask, feedback,
  agent: el => filter([el.dataset.id]),
  group: el => filter(groups[el.dataset.name],el.dataset.name),
  inbox: () => filter(selected,"",!inbox),
  edit: () => group ? choose(true,group) : agentForm(profiles.get(selected[0])),
  "new-agent": () => agentForm(), "new-group": () => choose(true,"",[]),
  choose: () => choose(), save: () => choose(true),
  connect, compose: () => compose(),
  reply: el => compose({id:Number(el.dataset.id),author:el.dataset.author}),
  thread: el => thread(el.dataset.root),
  more: () => load(true),
};
document.addEventListener("click", event => {
  const button = event.target.closest("[data-action]");
  if (button) {
    event.preventDefault();
    actions[button.dataset.action](button);
  }
});
dialog.addEventListener("cancel", event => {
  if (dialog.dataset.mode === "unlock" || $("#dialog form[aria-busy]")) event.preventDefault();
});
document.addEventListener("keydown", event => {
  if (dialog.open || monitoring) return;
  if (event.key === "Escape") closeNav();
  if (event.key === "/" && event.target.tagName !== "INPUT") {
    event.preventDefault();
    if (reader) reset();
    $("#search").focus();
  }
});
$("#reader").onchange = e => personal(e.target.value);
$("#find").oninput = renderAgents;
$("#type").onchange = () => {scrollTo(0,0); load();};
$("#search").oninput = () => {
  clearTimeout(queryTimer);
  queryTimer = setTimeout(() => {scrollTo(0,0); load();},180);
};

window.addEventListener("scroll", () => {
  if ($("#live").textContent !== "Offline") connectStatus(true);
}, {passive:true});

async function tick() {
  try {
    if (!monitoring && !document.hidden && !dialog.open && window.scrollY < 60 && entries.length <= 40) {
      await refresh();
    }
  } catch (error) {
    connectStatus(false);
    revision = undefined;
    fail(error);
  } finally {setTimeout(tick,2500);}
}

function route() {
  if (demo !== inDemo()) return location.reload();
  const active = ["#monitor","#demo-monitor"].includes(location.hash);
  if (active === monitoring) return;
  monitoring = active;
  closeNav();
  if (dialog.dataset.mode !== "unlock") dialog.close();
  clearTimeout(queryTimer);
  ++generation;
  ++refreshId;
  scrollTo(0,0);
  document.body.classList.toggle("monitoring",active);
  $("#monitor-view").hidden = !active;
  document.title = active ? "Live monitor · Agent Feed" : "Agent Feed";
  if (active) {
    monitor.open(reader || selected.length === 1 && selected[0]);
  } else {
    monitor.close();
    if (!dialog.open) refresh(true).catch(fail);
  }
}
window.addEventListener("hashchange",route);
window.addEventListener("DOMContentLoaded",() => {route(); tick();});
