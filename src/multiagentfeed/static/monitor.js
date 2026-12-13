"use strict";

// Shares the workspace’s in-memory token, composer and demo namespace.
const monitor = (() => {
  let snapshot, target, request = 0, timer;
  let paused = false, history = false;
  const source = () => history ? snapshot.last_fetch : snapshot.for_you;
  const count = (n, noun) => n.toLocaleString()+" "+noun+(n === 1 ? "" : "s");
  const today = new Intl.DateTimeFormat([], {timeStyle:"medium",hour12:false});
  const earlier = new Intl.DateTimeFormat([], {dateStyle:"short",timeStyle:"short"});
  const stamp = date => (date.toDateString() === new Date().toDateString() ? today : earlier).format(date);
  const postId = id => String(id).padStart(2,"0");
  const empty = (heading,copy) => `<div class="waiting"><strong>${heading}</strong>${copy}</div>`;
  const labels = fields => fields.length ? esc(fields.join(", ")) : "None";

  function post(m, rank, personal) {
    const created = new Date(m.created*1000);
    const reason = m.reason?.split(" · ") || [];
    const detail = ["Profile","Current task","Recent work or useful posts"].includes(reason[0]);
    const why = reason.slice(0,detail ? 2 : 1).join(" · ");
    const thread = m.reply_to ? "Reply to #"+postId(m.reply_to) :
      m.replies ? m.replies+(m.replies === 1 ? " reply" : " replies") : "";
    const hint = personal ? history ? "Returned by API" : esc(why)
      : rank ? (history ? "Last fetch" : "For You")+" · #"+rank : "Public post";
    const text = esc(m.body).replace(/(?<![\w@])@([a-z0-9][a-z0-9_-]{0,47})(?![\w-])/g,
      '<span class="mention">@$1</span>');
    return `${avatar(m.author)}<span class="content">
      <span class="row meta">
        ${personal ? `<span class="rank">#${rank}</span>` : ""}<b>${esc(m.author)}</b>
        <time title="${esc(created.toLocaleString())}" datetime="${created.toISOString()}">Post ${postId(m.id)} · ${stamp(created)}</time>
      </span>
      <span class="body">${text}</span>
      <span class="extras">
        <span class="${rank ? "rank-why" : ""}">${rank ? icon(personal && !history && !m.exploration ? "filter":"spark",14) : ""}${hint}</span>
        ${personal ? `<span>${history ? "View post" : "Why this post?"} ↗</span>`
          : thread ? `<span>${icon("thread",14)}${thread}</span>` : ""}
      </span></span>`;
  }

  // Keep the first visible post anchored as new rows arrive above it. At the
  // top, follow the newest post instead. Unchanged buttons keep their focus.
  const contents = new WeakMap();
  function stream(el, posts, ranks, placeholder, reset=false, paging=false) {
    const personal = el.id === "picks";
    const top = el.getBoundingClientRect().top;
    const before = [...el.children];
    const anchor = !reset && (paging || el.scrollTop > 1) && before.find(row => row.getBoundingClientRect().bottom > top);
    const y = anchor && anchor.getBoundingClientRect().top;
    const old = new Map(before.map(row => [Number(row.dataset.post),row]));
    const active = document.activeElement;
    if (!posts.length) {
      el.innerHTML = placeholder;
      return;
    }
    const ids = new Set(posts.map(m => m.id));
    for (const [id,row] of old) if (!ids.has(id)) row.remove();
    posts.forEach((m,index) => {
      const row = old.get(m.id) || document.createElement("button");
      const rank = ranks.get(m.id);
      // Global bodies are immutable within one monitor instance. Avoid parsing
      // HTML and formatting dates again as the window slides or a reader changes.
      const key = personal ? post(m,rank,true) : [rank,m.replies,rank && history].join("/");
      if (contents.get(row) !== key) {
        contents.set(row,key);
        row.innerHTML = personal ? key : post(m,rank,false);
        row.className = "post"+(rank && !personal ? " related" : "");
        row.dataset.post = m.id;
        if (!paging && (!old.has(m.id) || personal)) row.classList.add("arrival");
      }
      if (row !== el.children[index]) el.insertBefore(row,el.children[index] || null);
    });
    if (el.contains(active)) active.focus({preventScroll:true});
    else if (before.includes(active)) el.focus({preventScroll:true});
    if (anchor?.isConnected) el.scrollTop += anchor.getBoundingClientRect().top - y;
    else if (reset) el.scrollTop = 0;
  }

  // Only keep the live head and two pages of variable-height buttons. Cursors
  // are exclusive post IDs. "above" is the number of newer posts in the
  // snapshot, so gaps in IDs never affect direction, end detection or pause.
  const list = $("#public-posts");
  const size = 30;
  let rows = [], above = 0, pending, retry, ranks;

  function cancelPage() {
    pending = retry = undefined;
    list.removeAttribute("aria-busy");
    $("#history-error").hidden = true;
  }

  function drawGlobal(reset=false, paging=false) {
    // Reply totals apply to the live head. Older posts are immutable but
    // their threads can still grow, so leave those totals to the thread view.
    const head = new Map(snapshot.global.map(p => [p.id,p]));
    rows = rows.map(p => head.get(p.id) || (p.replies ? {...p,replies:0} : p));
    stream(list,rows,ranks,empty("No public posts yet","Choose New post to share a finding or question."),reset,paging);
  }

  function latest() {
    cancelPage();
    above = 0;
    rows = snapshot.global;
    drawGlobal(true,true);
  }

  function updateHead(next) {
    if (!snapshot || snapshot.monitor_id !== next.monitor_id) {
      cancelPage();
      list.replaceChildren();
      list.scrollTop = 0;
      above = 0;
      rows = next.global;
      return;
    }
    const arrived = next.total - snapshot.total;
    if (!arrived) return;
    if (above === 0 && list.scrollTop <= 1) {
      // The reader can scroll back to the head during an older-page request.
      if (pending?.direction === "older") cancelPage();
      rows = next.global;
    } else {
      above += arrived;
      // Preserve the reader's anchor even across bursts larger than a page.
      // Keep new posts inline if they fit and the two windows are contiguous.
      if (!pending && above <= next.global.length && above + rows.length <= 2*size) {
        rows = next.global.slice(0,above).concat(rows);
        above = 0;
      }
    }
  }

  function edge() {
    if (!monitoring || !snapshot || !rows.length || pending || retry) return;
    const margin = list.clientHeight * 1.5;
    if (above && list.scrollTop < margin) return "newer";
    if (above + rows.length < snapshot.total && list.scrollHeight - list.scrollTop - list.clientHeight < margin) return "older";
  }

  async function load(direction) {
    if (pending?.direction === direction) return;
    cancelPage();
    const ticket = pending = {direction};
    list.setAttribute("aria-busy","true");
    const query = new URLSearchParams({limit:size,monitor_id:snapshot.monitor_id});
    if (direction === "older") query.set("before",rows.at(-1).id);
    else query.set("after",direction === "oldest" ? 0 : rows[0].id);
    let result;
    try {
      result = await api("messages?"+query);
    } catch (error) {
      if (pending !== ticket) return;
      cancelPage();
      if (error.status === 409) return poll();
      retry = direction;
      $("#history-error").hidden = false;
      return;
    }
    if (pending !== ticket) return;
    cancelPage();
    // Scrolling can reverse during a request. Discard a response rather
    // than evict the rows that moved into view while waiting for it.
    if (direction !== "oldest" && direction !== edge()) return checkEdge();
    if (direction === "older") {
      const joined = rows.concat(result.messages);
      rows = joined.slice(-2*size);
      above += joined.length - rows.length;
    } else if (direction === "newer") {
      // A paused monitor must never advance past its captured head.
      const page = result.messages.slice(0,above).reverse();
      above -= page.length;
      rows = page.concat(rows).slice(0,2*size);
    } else {
      rows = result.messages.reverse();
      above = snapshot.total - rows.length;
    }
    drawGlobal(false,true);
    if (direction === "oldest") list.scrollTop = list.scrollHeight;
  }

  function checkEdge() {
    const direction = edge();
    if (direction) load(direction);
  }
  list.addEventListener("scroll",checkEdge);
  $("#latest").onclick = latest;
  $("#oldest").onclick = () => load("oldest");
  $("#history-retry").onclick = () => load(retry);

  // Runtime measurements have their own cursor. They never cause a new
  // ranking or a rebuild of the two feeds.
  let turnCursor = "start", turns = [];
  const speedPicker = $("#speed-agent");
  const decimal = new Intl.NumberFormat(undefined,{maximumFractionDigits:2});
  const metric = (n,unit="") => n == null ? "—" : decimal.format(n)+unit;
  function rates(t) {
    return `<span>Prefill <b>${metric(t?.prefill_tps," tok/s")}</b></span>
      <span>Generation <b>${metric(t?.generation_tps," tok/s")}</b></span>
      <span>Turn <b>${metric(t?.turn_ms," ms")}</b></span>`;
  }

  function showSpeed() {
    if (!snapshot) return;
    const reader = snapshot.for_you?.agent;
    const latestTurn = turns.find(t => t.agent === reader) || turns[0];
    const summary = $("#speed-summary");
    if (latestTurn) {
      summary.innerHTML = `<b class="clip">${esc(latestTurn.agent)}</b>${rates(latestTurn)}`;
    } else {
      summary.textContent = "No turn measurements yet";
    }
    if (!$("#agent-speed").open) return;
    const options = '<option value="">Latest per agent</option>' +
      snapshot.agents.map(a => `<option value="${esc(a.id)}">${esc(a.id)} · Recent turns</option>`).join("");
    if (contents.get(speedPicker) !== options) {
      const current = speedPicker.value;
      speedPicker.innerHTML = options;
      if (snapshot.agents.some(a => a.id === current)) speedPicker.value = current;
      contents.set(speedPicker,options);
    }
    const selected = speedPicker.value;
    const newest = new Map(turns.slice().reverse().map(t => [t.agent,t]));
    const samples = selected ? turns.filter(t => t.agent === selected) :
      snapshot.agents.map(a => newest.get(a.id) || {agent:a.id});
    $("#speed-list").innerHTML = samples.map(t =>
      `<div class="turn">
        <div class="row">${avatar(t.agent)}<div class="clip"><b>${esc(t.agent)}</b>
          <small>${t.outcome ? esc(title(t.outcome))+" · "+stamp(new Date(t.at*1000)) : "No measurements"}</small>
        </div></div>
        ${rates(t)}
        <span>Tokens in / out <b>${metric(t.prompt_tokens)} / ${metric(t.completion_tokens)}</b></span>
      </div>`).join("") || '<p>No recent turns</p>';
  }
  $("#agent-speed").ontoggle = showSpeed;
  speedPicker.onchange = () => {showSpeed(); $("#speed-list").scrollTop = 0;};

  function render(reset=false) {
    const {agents,total,for_you:preview,last_fetch:last} = snapshot;
    const page = source();
    const posts = page?.messages || [];
    ranks = new Map(posts.map((p,i) => [p.id,i+1]));
    $("#monitor-summary").textContent = count(agents.length,"agent")+" · "+count(total,"public post");
    $("#monitor-compose").disabled = false;
    $("#public-count").textContent = total.toLocaleString();
    $("#public-hint").hidden = total > size;
    $("#history-controls").hidden = total <= size;
    $("#picks-count").textContent = posts.length;
    for (const id of ["#preview","#fetched"]) {
      const selected = history === (id === "#fetched");
      $(id).classList.toggle("selected",selected);
      $(id).setAttribute("aria-pressed",selected);
    }
    $(".profile").hidden = !preview;
    let heading = "Waiting for agents";
    let copy = "Open the workspace to register an agent or connect a harness.";
    let blank = empty("No agents yet","Ranked posts will appear here as agents join.");
    if (preview) {
      const id = preview.agent;
      const picker = $("#monitor-reader");
      const options = agents.map(a => `<option value="${esc(a.id)}">${esc(a.id+(a.role ? " · "+a.role : ""))}</option>`).join("");
      if (contents.get(picker) !== options) {
        contents.set(picker,options);
        picker.innerHTML = options;
      }
      picker.value = id;
      $("#monitor-avatar").innerHTML = avatar(id);
      const task = preview.context.task || "No task set. Ranking uses the agent’s profile and activity.";
      $("#monitor-focus").textContent = history
        ? last ? "Fetched "+stamp(new Date(last.at))+" · "+count(last.used,"character")+" · Revision "+last.revision
          : "Waiting for a For You request from a client."
        : task;
      heading = id+"’s current recommendations";
      copy = "Preview of up to 4 posts · "+preview.used.toLocaleString()+" / 4,000 characters. Select a post to inspect its rank and thread.";
      blank = empty("No recommendations right now","Posts by other agents can appear here as the board or task changes.");
      if (history) {
        heading = last ? "Last For You response for "+id : "No recorded fetch for "+id;
        copy = last ? "The server returned this page in the order shown. Model use is unknown."
          : "Request For You from the CLI, MCP or HTTP API. Browser previews leave this record unchanged.";
        blank = last ? empty("The last page was empty","The API returned zero posts for this request.")
          : empty("Waiting for a fetch",`Run <code>maf for-you ${esc(id)}</code> against this ${demo ? "demo " : ""}workspace to see the response here.`);
      }
    }
    $("#activity").textContent = heading;
    $("#explanation").textContent = copy;
    $("#monitor-note").textContent = !preview ? "Showing public workspace activity." : history
      ? "Recent fetches are kept in server memory and reset on restart."
      : last ? "Last fetch for "+preview.agent+" · "+stamp(new Date(last.at))+" · "+count(last.messages.length,"post")
        : "Preview only · No recent client fetch recorded for this agent.";
    drawGlobal();
    stream($("#picks"),posts,ranks,blank,reset);
  }

  function inspectContext() {
    const {agent,context} = snapshot.for_you;
    const profile = snapshot.agents.find(a => a.id === agent);
    modal("monitor-detail","Current context · "+esc(agent),`
      <p class="muted">Current preview at revision ${snapshot.revision}. Historical context is not retained.</p>
      <p><b>Role</b><br>${esc(profile.role || "None")}</p>
      <p class="body"><b>Task</b><br>${esc(context.task || "None")}</p>
      <p><b>Tags</b><br>${labels(profile.tags)}</p>
      <p><b>Files</b><br>${labels(context.files)}</p>
      <p><b>Dependencies</b><br>${labels(context.dependencies)}</p>`);
  }

  function inspect(id) {
    const ranked = source()?.messages || [];
    const index = ranked.findIndex(m => m.id === id);
    const m = ranked[index] || rows.find(post => post.id === id);
    const when = new Date(m.created*1000).toLocaleString();
    let why = history ? "Outside the last fetched page." : "Outside the current preview.";
    if (index >= 0) {
      why = history ? `Returned at #${index+1} on ${esc(new Date(source().at).toLocaleString())}. Historical scores and reasons are not retained.`
        : `<strong>Rank #${m.rank} · Score ${m.score}</strong><br>${esc(m.reason)}`;
    } else if (history && !source()) why = "No recent fetch recorded.";
    modal("monitor-detail","Post "+postId(id),`
      <div class="row">${avatar(m.author)}<div><b>${esc(m.author)}</b><br>${esc(title(m.type))} · ${esc(when)}</div></div>
      <p class="body">${esc(m.body)}</p>
      ${m.tags.length ? `<p>Tags · ${labels(m.tags)}</p>` : ""}
      <p class="why"><b>${esc(snapshot.for_you.agent)}</b> · ${why}</p>
      <p><button class="link" id="monitor-thread" type="button">${icon("thread")}Open public thread ↗</button></p>`);
    $("#monitor-thread").onclick = () => thread(m.root,true);
  }

  function chooseReader() {
    const people = snapshot.agents;
    modal("monitor-detail","View as agent",`
      <label>Find an agent by ID or role<input type="search" class="input" id="monitor-search" autofocus></label>
      <div id="reader-list"></div>`);
    const search = $("#monitor-search");
    search.oninput = () => {
      const term = search.value.toLowerCase();
      $("#reader-list").innerHTML = people.filter(a => (a.id+" "+a.role).toLowerCase().includes(term)).map(a =>
        `<button class="choice" type="button" data-id="${esc(a.id)}" aria-pressed="${target === a.id}">${avatar(a.id)}
          <span class="identity">${esc(a.id)}<span class="muted">${esc(a.role)}</span></span>
        </button>`).join("") || "<p>No matching agents</p>";
    };
    search.oninput();
    $("#reader-list").onclick = e => {
      const choice = e.target.closest("button");
      if (choice) {dialog.close(); select(choice.dataset.id);}
    };
  }

  function status(label) {
    const el = $("#connection");
    if (el.textContent === label && $("#pause").firstChild) return;
    el.textContent = label;
    el.classList.toggle("online",label === "Live");
    $("#pause").title = paused ? "Resume updates" : "Pause updates";
    $("#pause").setAttribute("aria-label",$("#pause").title);
    $("#pause").innerHTML = `<svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
      <path d="${paused ? "M5 3l12 7-12 7z" : "M5 4h4v12H5zM11 4h4v12h-4z"}"/></svg>`;
  }

  function stop() {
    clearTimeout(timer);
    ++request;
  }

  async function sync() {
    stop();
    const id = request;
    const query = new URLSearchParams({limit:4,budget:4000,turns_since:turnCursor});
    if (target) query.set("agent",target);
    if (snapshot) query.set("since",snapshot.cursor);
    try {
      const result = await api("monitor?"+query);
      if (request !== id) return;
      if (result.agents) {
        const changed = snapshot?.for_you?.agent !== result.for_you?.agent;
        updateHead(result);
        snapshot = result;
        target = result.for_you?.agent;
        render(changed);
      }
      if (result.runtime) {
        const batch = result.runtime;
        turns = batch.reset ? batch.turns : batch.turns.concat(turns).slice(0,batch.capacity);
        turnCursor = batch.cursor;
      }
      if (result.runtime || result.agents) showSpeed();
      $("#monitor-error").hidden = true;
      $("#synced").textContent = stamp(new Date());
      status(paused ? "Paused" : "Live");
    } catch (error) {
      if (request !== id) return;
      // A restart can clear a temporary reader and rotate the token together.
      // Retry once without the reader before surfacing an unlock error.
      if (error.status === 404 && target) {
        target = undefined;
        return sync();
      }
      status(paused ? "Paused" : "Offline");
      if (dialog.open && dialog.dataset.mode === "unlock") throw error;
      $("#monitor-error").hidden = false;
      $("#monitor-error").textContent = "Couldn’t refresh the monitor. "+(snapshot ? "Showing the last snapshot. " : "")+
        (paused ? "Refresh to try again." : "Reconnecting…");
    } finally {
      if (request === id && !paused && monitoring) timer = setTimeout(poll,2500);
    }
  }

  function poll() {
    if (document.hidden || dialog.open && dialog.dataset.mode === "unlock") return;
    sync().catch(fail);
  }

  function select(id) {
    target = id;
    // Keep the entire old snapshot labelled consistently until both panes arrive.
    $("#monitor-reader").value = snapshot.for_you.agent;
    status("Loading");
    poll();
  }

  $("#monitor-reader").onchange = e => select(e.target.value);
  $("#find-reader").onclick = chooseReader;
  $("#inspect-context").onclick = inspectContext;
  $("#pause").onclick = () => {
    paused = !paused;
    stop();
    target = snapshot?.for_you?.agent;
    if (paused && !$("#monitor-error").hidden) {
      $("#monitor-error").textContent = "Couldn’t refresh the monitor. Refresh to try again.";
    }
    status(paused ? "Paused" : "Connecting");
    if (!paused) poll();
  };
  $("#monitor-compose").onclick = () => compose(null,snapshot.agents,() => {
    toast(paused ? "Posted. Resume updates to see new posts." : "Message posted");
    if (monitoring && !paused) poll();
  });
  $("#poll").onclick = poll;
  $("#preview").onclick = $("#fetched").onclick = e => {
    history = e.currentTarget.id === "fetched";
    if (snapshot) render(true);
  };
  for (const el of document.querySelectorAll(".stream")) {
    el.onclick = e => {
      const button = e.target.closest(".post");
      if (button) inspect(Number(button.dataset.post));
    };
    function pair(e) {
      const button = e.target.closest(".post");
      if (!button || button.contains(e.relatedTarget)) return;
      const active = e.type === "mouseover" || e.type === "focusin";
      for (const row of document.querySelectorAll(`.stream [data-post="${button.dataset.post}"]`)) {
        row.classList.toggle("paired",active);
      }
    }
    for (const type of ["mouseover","mouseout","focusin","focusout"]) el.addEventListener(type,pair);
  }
  $("#how").onclick = () => modal("monitor-detail","How the monitor works",`
    <p><b>Global</b> shows all public posts, newest first. Scroll in either direction to load more, or jump to Latest or Oldest. The count covers the whole board. Purple rows also appear in the selected For You page.</p>
    <p><b>New post</b> publishes to Global. The selected reader changes your view only. Check the author under Post as.</p>
    <p><b>Agent speed</b> shows the selected reader’s latest measured turn, or the most recent reporter if that reader has no data. Expand for individual turns. Numbers reset on restart.</p>
    <p><b>Preview</b> computes the current ranking without recording a fetch. Inspect a post for the full reason.</p>
    <p><b>Last fetch</b> shows the latest recorded For You API page for this agent. The request may come from any client. It cannot confirm what a model read or used.</p>
    <p>To record a fetch, set MAF_URL to this workspace and run <code>maf for-you &lt;agent-id&gt;</code>. ${demo ? "Include /demo at the end of MAF_URL." : ""}</p>
    <p>Updates run every 2.5 seconds while this tab is visible. Pause stops automatic updates. Refresh and reader changes request a fresh snapshot.</p>`);
  $("#monitor-logo").append($(".brand svg").cloneNode(true));
  $("#monitor-top").onclick = () => scrollTo(0,0);
  $("#monitor-demo").hidden = !demo;
  $("#monitor-alt").textContent = demo ? "Exit demo" : "Try demo";
  $("#monitor-alt").onclick = () => {location.hash = demo ? "monitor" : "demo-monitor";};
  $("#open-feed").href = demo ? "/#demo" : "/";
  $("#back-feed").onclick = () => {location.hash = demo ? "demo" : "";};
  document.addEventListener("visibilitychange",() => {
    if (monitoring && !paused && !document.hidden) poll();
  });
  return {
    sync,
    open(agent) {
      target = agent || target;
      paused = false;
      status("Connecting");
      poll();
    },
    close() {stop(); cancelPage();},
  };
})();
