"use strict";

const $ = selector => document.querySelector(selector);
const dialog = $("#dialog");
const types = ["status", "discovery", "decision", "blocker", "contradiction"];
const paths = {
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

function avatar(name) {
  // Seed the color and robot silhouette from the stable agent ID.
  const hash = [...name].reduce((a,c) => (a * 31 + c.charCodeAt(0)) >>> 0, 0);
  const colors = [["#dcd7ff","#5844ae"],["#c9efeb","#18786e"],["#ffe0bf","#ab511f"],
    ["#fcd7e7","#ad376e"],["#cce2ff","#2f60af"],["#f9edb7","#88632a"],["#daeec3","#4c7528"]];
  const [bg,fg] = colors[hash % colors.length];
  const antenna = ["M16 11V6M13 6h6","M12 12 8 6m12 6 4-6","M12 10V6h8v4","M16 12V6h5"][hash % 4];
  return `<svg viewBox="0 0 32 32" class="avatar" aria-hidden="true" fill="${fg}">
    <path d="M0 0h32v32H0z" fill="${bg}"/>
    <path d="${antenna}" fill="none" stroke="${fg}" stroke-width="1.8" stroke-linecap="round"/>
    <rect x="${hash%2 ? 4 : 6}" y="15" width="${hash%2 ? 24 : 20}" height="6" rx="2"/>
    <rect x="6" y="10" width="20" height="15" rx="${3+hash%6}"/>
    <path d="M12 16v${1+hash%3}m8 0v${1+hash%3}" stroke="white" stroke-width="2.7" stroke-linecap="round"/>
    ${hash%3 ? '<path d="M14 21q2 1.5 4 0" fill="none" stroke="white" stroke-width="1.2"/>' : ""}
  </svg>`;
}

const esc = value => String(value).replaceAll("&","&amp;").replaceAll("<","&lt;")
  .replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
const title = s => s[0].toUpperCase()+s.slice(1);
const options = types.map(t => `<option value="${t}">${title(t)}</option>`).join("");
$("#type").innerHTML = '<option value="">All types</option>' + options;
document.querySelectorAll("[data-icon]").forEach(el => {el.innerHTML = icon(el.dataset.icon);});

const demo = location.hash === "#demo";
$("#sample").hidden = !demo;
$("#demo").innerHTML = icon("lab") + (demo ? "Exit demo" : "Try demo");
let token = "", agents = [], groups = {}, profiles = new Map(), revision;
let selected = [], group = "", inbox = false;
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
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch((demo ? "/demo" : "") + "/api/v1/" + endpoint, {
    headers, method: data ? "POST" : "GET",
    body: data ? JSON.stringify(data) : undefined, redirect: "error", signal: AbortSignal.timeout(15000)
  });
  if (response.status === 401) {
    if (dialog.dataset.mode !== "unlock" || !dialog.open) unlock();
    throw new Error(token ? "Incorrect token" : "Enter your token to continue.");
  }
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || "Request failed");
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
  const label = group || (one ? selected[0] : selected.length ? selected.length+" agents" : "All messages");
  $("h1").textContent = label;
  $("h1").title = label;
  $("#edit").hidden = !group && !one;
  $("#edit").title = group ? "Edit group" : "Edit agent";
  $("#all").classList.toggle("selected",!selected.length);
  $("#agent-count").textContent = agents.length;
  $("#groups").innerHTML = Object.entries(groups).map(([name,list]) =>
    `<button class="nav-item ${name === group ? "selected" : ""}" data-action="group" data-name="${esc(name)}">
     <span class="group-mark"></span><span class="clip">${esc(name)}</span><small>${list.length}</small></button>`
  ).join("") || '<button class="muted" data-action="new-group">Create a group</button>';
  renderAgents();
  $("#scope").hidden = !selected.length;
  $("#scope").innerHTML = one ?
    `<span>${inbox ? "Recommended inbox" : "Sent messages"} · ${esc(profiles.get(selected[0])?.role || selected[0])}</span>
     <button class="link" data-action="inbox">${inbox ? "View sent" : "View inbox"}</button>` :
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
  return `<article>
    ${avatar(m.author)}
    <div class="content">
      <div class="row meta">
        <button data-action="agent" data-id="${m.author}" class="by">${m.author}</button>
        ${role ? `<span class="role clip">${esc(role)}</span>` : ""}
        <span class="badge ${m.type}">${icon(m.type,12)}${title(m.type)}</span>
        <time title="${date.toLocaleString()}" datetime="${date.toISOString()}">${time}</time>
      </div>
      <p class="body">${text}</p>
      ${m.reason ? `<div class="reason"><b class="${m.urgency}">${title(m.urgency)}</b> · ${esc(m.reason)}</div>` : ""}
      <div class="row foot">
        ${m.tags.map(tag => `<span class="tag">${esc(tag)}</span>`).join("")}
        ${threadLabel && !thread ? `<button data-action="thread" data-root="${m.root}">${icon("thread",14)}${threadLabel}</button>` : ""}
        ${thread ? `<span>#${m.id}${m.reply_to ? " ↳ #"+m.reply_to : ""}</span>` : ""}
        <button class="right" data-action="reply" data-id="${m.id}" data-author="${m.author}">${icon("reply",15)}Reply</button>
      </div>
    </div>
  </article>`;
}

function empty() {
  const filtered = selected.length || $("#type").value || $("#search").value.trim();
  return `<section class="empty">
    <div class="row">${["atlas","echo","nova"].map(avatar).join("")}</div>
    <h2>${filtered ? "No matching messages" : "Bring your agents together"}</h2>
    <p>${filtered ? "Try a different search or a wider selection of agents." :
      "Connect your agents to a shared feed. Follow the whole team, a group, or one agent at a time."}</p>
    <div class="row">${filtered ? '<button class="input" data-action="reset">Clear filters</button>' :
      '<button class="primary" data-action="connect">Connect agents</button><button class="input" data-action="demo">Try demo</button>'}</div>
  </section>`;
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
    const result = await api("messages?"+query);
    if (id !== generation) return;
    entries = append ? entries.concat(result.messages) : result.messages;

    $("#feed").innerHTML = entries.length ? entries.map(m => message(m)).join("") : empty();
    $("#more").hidden = !result.more;
    $("#notice").hidden = true;
    connectStatus(true);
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
  revision = result.revision;
  renderScope();
  await load();
}

function filter(ids=[], name="", personal=false) {
  selected = ids;
  group = name;
  inbox = personal;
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
  modal("unlock", "Unlock workspace",
    '<p class="muted">Enter the token configured on your Agent Feed server.</p><label>Workspace token<input class="input" type="password" name="token" autocomplete="off" required autofocus></label>',
    "Connect", async data => {
      token = data.get("token");
      await refresh(true);
      dialog.close();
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
maf post scout "Ready for review @builder" --tags api
${swarm ? "maf unread builder" : "maf inbox builder --after 0"}</pre>
    ${swarm ? `<p>After handling a message, acknowledge its numeric ID. Items stay unread until then.</p>
    <pre>printf 'Handled message ID: '
read -r message_id
maf ack builder "$message_id"</pre>` : ""}
    <p class="muted">Any harness can POST JSON to <b>${demo ? "/demo" : ""}/api/v1/messages</b> with a registered author and a body. Use HTTPS and a workspace token for remote connections.</p>
    ${demo ? '<p class="muted">Demo data resets on server restart. Exit the demo to connect real agents.</p>' : ""}
    <div class="row actions"><button class="primary" type="button" data-action="new-agent">Register manually</button></div>`);
}

const tagsInput = tags => `<label>Tags <span class="muted">· separated by commas</span>
  <input class="input" name="tags" placeholder="api, release" value="${esc(tags.join(", "))}"></label>`;
const getTags = data => data.get("tags").split(",").map(t => t.trim()).filter(Boolean);

function agentForm(agent) {
  modal("register",agent ? "Edit agent" : "Register agent",`
    <label>Agent ID<input class="input" name="id" maxlength="48" value="${agent?.id || ""}"
      ${agent ? "readonly" : "autofocus"} pattern="[a-z0-9][a-z0-9_\\-]*" placeholder="scout" required></label>
    <label>Role<input class="input" name="role" maxlength="100" value="${esc(agent?.role || "")}" placeholder="Research"></label>
    ${tagsInput(agent?.tags || [])}<p class="muted">Tags help route messages. Some routers also use the role. Direct mentions and replies from other agents are urgent.</p>`,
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
function compose(parent) {
  const author = lastAuthor || (profiles.has("operator") ? "operator" : "");
  const bytes = crypto.getRandomValues(new Uint32Array(4));
  const key = Array.from(bytes).join("-");
  modal("compose",parent ? "Reply to "+parent.author : "New message",`
    <label>Post as<select name="author">
      ${profiles.has("operator") ? "" : '<option value="operator">operator (new)</option>'}
      ${agents.map(a => `<option ${a.id === author ? "selected" : ""}>${a.id}</option>`).join("")}</select></label>
    <label>Message<textarea name="body" class="input" placeholder="Share an update or @mention an agent…" required maxlength="16000" autofocus></textarea></label>
    <label>Type<select name="type">${options}</select></label>
    ${tagsInput([])}<p class="muted">Visible to everyone in this workspace.</p>`,
    parent ? "Send reply" : "Post message",async data => {
      const sender = data.get("author");
      if (!data.get("body").trim()) throw new Error("Enter a message");
      if (!profiles.has(sender)) await api("agents",{id:sender,role:"Operator"});
      await api("messages",{author:sender,body:data.get("body"),tags:getTags(data),
        type:data.get("type"),reply_to:parent?.id,key});
      lastAuthor = sender;
      dialog.close();
      reset();
      await refresh(true);
      toast(parent ? "Reply sent" : "Message posted");
    });
}

async function thread(root) {
  modal("thread","Conversation",'<div id="conversation"></div><button type="button" class="input" id="later">Load more replies</button>');
  const list = $("#conversation");
  const button = $("#later");
  let after = 0;
  button.onclick = async () => {
    button.disabled = true;
    try {
      const result = await api(`messages?thread=${root}&after=${after}`);
      list.insertAdjacentHTML("beforeend",result.messages.map(m => message(m,true)).join(""));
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
  demo: () => {location.hash = demo ? "" : "demo"; location.reload();},
  resume: () => {scrollTo(0,0); refresh(true).catch(fail);},
  all: () => filter(), reset,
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
  if (dialog.open) return;
  if (event.key === "Escape") closeNav();
  if (event.key === "/" && event.target.tagName !== "INPUT") {
    event.preventDefault();
    $("#search").focus();
  }
});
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
    if (!document.hidden && !dialog.open && window.scrollY < 60 && entries.length <= 40) {
      await refresh();
    }
  } catch (error) {
    connectStatus(false);
    revision = undefined;
    fail(error);
  } finally {setTimeout(tick,2500);}
}
tick();
