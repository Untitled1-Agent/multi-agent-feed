// Optional Playwright check with a fresh server and a second HTTP client.
// PYTHON=python node tests/monitor.cjs
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {once} = require("node:events");
const {mkdtempSync, rmSync} = require("node:fs");
const {tmpdir} = require("node:os");
const {join} = require("node:path");
const {chromium} = require("playwright");

async function smoke() {
  const temp = mkdtempSync(join(tmpdir(),"maf-monitor-"));
  let token = "monitor-fixture-".repeat(3);
  let browser, server;
  async function start(port="0") {
    server = spawn(process.env.PYTHON || "python3", [
      "-m","multiagentfeed","serve","--db",join(temp,"test.db"),"--port",port
    ],{env:{...process.env,MAF_TOKEN:token},stdio:["ignore","pipe","inherit"]});
    const startup = await Promise.race([
      once(server.stdout,"data"), once(server,"exit").then(() => {throw Error("Server stopped");})
    ]);
    return startup[0].toString().trim().split(" ").at(-1);
  }
  async function stop() {
    if (server && server.exitCode === null && server.signalCode === null) {
      const stopped = once(server,"exit");
      server.kill();
      await stopped;
    }
  }
  const timer = setTimeout(() => server?.kill(),75000);
  try {
    const url = await start();
    browser = await chromium.launch({executablePath:process.env.MAF_CHROME});
    const page = await browser.newPage({viewport:{width:1280,height:840}});
    page.setDefaultTimeout(7500);
    page.on("pageerror",error => {throw error;});
    const writes = [];
    page.on("request",r => {
      if (r.method() !== "GET") writes.push(r.url());
      assert.ok(!r.url().includes(token));
    });
    const http = async (endpoint,data) => {
      const result = await page.request.fetch(url+"/api/v1/"+endpoint,{
        headers:{Authorization:"Bearer "+token},method:data ? "POST" : "GET",data
      });
      assert.ok(result.ok(),await result.text());
      return result.json();
    };
    const click = selector => page.locator(selector).first().click();
    const wait = selector => page.locator(selector).first().waitFor();
    const ids = selector => page.locator(selector+" .post").evaluateAll(rows => rows.map(row => Number(row.dataset.post)));
    const unlock = async (pass=token) => {
      await page.fill("input[name=token]",pass);
      await click("dialog [type=submit]");
    };
    const fits = () => page.evaluate(() => [document.documentElement,...document.querySelectorAll(".panel,.stream,.post")]
      .every(el => el.scrollWidth <= el.clientWidth+1));

    await page.goto(url+"#monitor");
    await unlock("wrong");
    await wait("dialog .error:has-text('Incorrect')");
    await unlock();
    await wait("#picks:has-text('No agents')");
    await http("agents",{id:"reader",role:"Test <strong>QA</strong>"});
    await http("agents",{id:"atlas",role:"Release"});
    await http("context",{id:"reader",task:"Investigate mobile <b>checkout</b> failures",files:["src/cart.py"]});
    await http("messages",{author:"atlas",body:"<i>Mobile</i> checkout fails on test devices."});
    await wait("#public-posts .related");
    assert.equal(await page.inputValue("#monitor-reader"),"reader");
    assert.equal(await page.locator("#monitor-view i,#monitor-focus b").count(),0);
    await click("#inspect-context");
    await wait("dialog:has-text('src/cart.py')");
    assert.equal(await page.locator("dialog strong").count(),0);
    await page.keyboard.press("Escape");
    await click("#picks .post");
    await wait("dialog .why:has-text('Rank #1')");
    await click("#monitor-thread");
    await wait("dialog article");
    assert.equal(await page.locator("dialog [data-action=reply]").count(),0);
    await page.keyboard.press("Escape");

    await click("#pause");
    await wait("#connection:text-is('Paused')");
    await http("messages",{author:"atlas",body:"A public reply",reply_to:1});
    await page.waitForTimeout(2800);
    assert.deepEqual(await ids("#public-posts"),[1]);
    await click("#pause");
    await wait("#public-posts [data-post='2']");
    assert.deepEqual(await ids("#public-posts"),[2,1]);

    await click("#back-feed");
    await wait("#feed article");
    await click("#foryou");
    await page.selectOption("#reader","reader");
    await wait("#feed article .match");
    await click("main [data-action=monitor]");
    await click("#fetched");
    await wait("#picks:has-text('Waiting for a fetch')");
    // No browser preview may be counted as a real fetch. A real fetch updates
    // the monitor even if the workspace revision itself is unchanged.
    const fetched = await http("for-you?agent=reader&limit=1");
    await wait("#picks .post");
    assert.deepEqual(await ids("#picks"),fetched.messages.map(m => m.id));
    await http("context",{id:"reader",task:"Investigate product search"});
    await http("messages",{author:"atlas",body:"Product search is slow"});
    await wait("#public-posts [data-post='3']");
    assert.deepEqual(await ids("#picks"),fetched.messages.map(m => m.id));
    await click("#preview");
    await wait("#monitor-focus:has-text('product search')");
    await page.selectOption("#monitor-reader","atlas");
    await wait("#activity:has-text('atlas')");
    await click("#fetched");
    await wait("#picks:has-text('Waiting for a fetch')");
    await click("#preview");

    // Preserve the selected reader and the scroll anchor during a new arrival.
    for (let i=0;i<18;i++) await http("messages",{author:"reader",body:"Progress report "+i+" ".repeat(2)+"x".repeat(100)});
    await click("#poll");
    await wait("#public-posts [data-post='21']");
    const anchor = await page.locator("#public-posts").evaluate(list => {
      list.scrollTop = 500;
      const item = [...list.children].find(row => row.getBoundingClientRect().top > list.getBoundingClientRect().top);
      return {id:item.dataset.post,top:item.getBoundingClientRect().top};
    });
    await http("messages",{author:"reader",body:"Another report"});
    await wait("#public-posts [data-post='22']");
    const row = page.locator('#public-posts [data-post="'+anchor.id+'"]');
    assert.ok(Math.abs((await row.boundingBox()).y-anchor.top) <= 1);
    assert.equal(await page.inputValue("#monitor-reader"),"atlas");

    const long = "x".repeat(48);
    await http("agents",{id:long,role:"x".repeat(100)});
    await http("messages",{author:long,body:"x".repeat(300)});
    await click("#poll");
    await wait("#public-posts [data-post='23']");
    await click("#find-reader");
    await page.fill("#monitor-search",long);
    await click("#reader-list button");
    await wait("#activity:has-text('"+long+"')");
    await page.emulateMedia({reducedMotion:"reduce"});
    for (const width of [320,390,768,1024,1280]) {
      await page.setViewportSize({width,height:800});
      assert.ok(await fits(),"Overflow at width "+width);
    }
    assert.equal(await page.locator(".post").first().evaluate(row => getComputedStyle(row).animationName),"none");

    await page.route("**/api/v1/monitor?*",route => route.abort());
    await click("#poll");
    await wait("#connection:text-is('Offline')");
    await wait("#monitor-error");
    assert.equal((await ids("#public-posts"))[0],23);
    await page.unroute("**/api/v1/monitor?*");
    await wait("#connection:text-is('Live')");
    assert.ok(await page.locator("#monitor-error").isHidden());

    // Browse in both directions with variable-height posts and a bounded DOM.
    await click("#pause");
    const burst = async n => {
      for (let i=0;i<n;i++) await http("messages",{author:"atlas",body:"Progress "+i+" "+("notes ".repeat(i))});
      await click("#poll");
    };
    const list = page.locator("#public-posts");
    const scroll = down => list.evaluate((el,end) => {el.scrollTop = end ? el.scrollHeight : 0;},down);
    const check = async (first,last) => {
      await wait(`#public-posts [data-post="${first}"]:first-child`);
      await wait(`#public-posts [data-post="${last}"]:last-child`);
      const batch = await ids("#public-posts");
      assert.ok(batch.length <= 60);
      assert.deepEqual(batch,Array.from({length:first-last+1},(_,i) => first-i));
    };
    await scroll(false);
    await burst(65);
    await check(88,59);
    await wait("#public-count:text-is('88')");
    await page.setViewportSize({width:320,height:760});
    assert.ok(await fits());
    await page.setViewportSize({width:1280,height:840});

    // Returning to the live head during a slow page request must still follow
    // a burst that replaces the entire previous snapshot.
    const paging = "**/api/v1/messages?*monitor_id=*";
    let release;
    const gate = new Promise(resolve => {release = resolve;});
    await page.route(paging,async route => {await gate; await route.continue();},{times:1});
    await scroll(true);
    await wait("#public-posts[aria-busy=true]");
    await scroll(false);
    await burst(31);
    await check(119,90);
    const done = page.waitForResponse(paging);
    release();
    await (await done).finished();

    await page.route(paging,route => route.abort(),{times:1});
    await scroll(true);
    await wait("#history-retry");
    await check(119,90);
    await click("#history-retry");
    await check(119,60);
    await scroll(true);
    await check(89,30);
    await scroll(true);
    await check(60,1);
    await click("#oldest");
    await check(30,1);
    await click('#public-posts [data-post="1"]');
    await wait("dialog:has-text('Post 01')");
    await page.keyboard.press("Escape");

    // Pausing still permits scrolling to the newest captured ID. Newer rows
    // must wait for a fresh monitor snapshot.
    await http("messages",{author:"atlas",body:"Hold until refresh"});
    await scroll(false);
    await check(60,1);
    await scroll(false);
    await check(90,31);
    await scroll(false);
    await check(119,60);
    await click("#latest");
    await check(119,90);
    await click("#pause");
    await check(120,91);

    // A runtime report changes the speed panel without refreshing either feed.
    await wait("#speed-summary:has-text('No turn measurements')");
    const speed = {agent:"atlas",key:"first",prefill_tps:351.25,generation_tps:41.5,
      turn_ms:812.5,prompt_tokens:123,completion_tokens:21,outcome:"posted"};
    const beforeTiming = await http("monitor?agent=atlas");
    await http("turns",speed);
    await wait("#speed-summary:has-text('351.25 tok/s')");
    assert.deepEqual(await http("monitor?agent=atlas"),beforeTiming);
    await click("#agent-speed summary");
    await wait("#speed-list:has-text('41.5 tok/s')");
    await wait("#speed-list:has-text('812.5 ms')");
    await page.selectOption("#speed-agent","atlas");
    await click("#pause");
    await http("turns",{...speed,key:"second",outcome:"abstained",prefill_tps:null});
    await click("#poll");
    await wait("#speed-list:has-text('Abstained')");
    assert.equal(await page.locator("#speed-list .turn").count(),2);
    assert.ok((await page.locator("#speed-list .turn").first().innerText()).includes("—"));
    assert.equal(await page.inputValue("#speed-agent"),"atlas");
    await page.setViewportSize({width:320,height:760});
    assert.ok(await fits());
    await click("#agent-speed summary");
    await click("#pause");
    assert.deepEqual(writes,[]); // Reading and switching perspectives never writes.
    await page.selectOption("#monitor-reader","reader");
    await wait("#activity:has-text('reader')");
    await click("#pause");
    await click("#oldest");
    await check(30,1);
    await page.setViewportSize({width:320,height:760});
    await click("#monitor-compose");
    assert.equal(await page.inputValue("select[name=author]"),"operator");
    assert.ok(await fits());
    const body = "How should we test the product search rollout?";
    await page.fill("textarea[name=body]",body);
    await page.fill("input[name=tags]","rollout, search");
    const operator = {id:"operator",role:"Release lead",tags:["testing"]};
    // Another tab registers the author while this tab's snapshot is paused.
    await http("agents",operator);
    const submit = () => click("dialog [type=submit]");
    // Lose the first response after commit, then challenge the retry for auth.
    // The form must keep the original message and key across both failures.
    const messages = url+"/api/v1/messages";
    await page.route(messages,async route => {
      assert.ok((await route.fetch()).ok());
      await route.abort();
    },{times:1});
    await submit();
    await wait("dialog.compose .error:not(:empty)");
    await page.route(messages,route => route.fulfill({status:401}),{times:1});
    await submit();
    await wait("dialog.unlock");
    await unlock();
    await wait("dialog.compose");
    assert.equal(await page.inputValue("textarea[name=body]"),body);
    assert.equal(await page.inputValue("input[name=tags]"),"rollout, search");
    await submit();
    await wait("#toast:has-text('Resume')");
    assert.equal(await page.textContent("#connection"),"Paused");
    await check(30,1);
    const pageForReader = await http("monitor?agent=reader");
    assert.equal(pageForReader.total,121);
    assert.deepEqual(pageForReader.agents.find(a => a.id === "operator"),{...operator,task:"",files:[],dependencies:[]});
    assert.equal(pageForReader.global[0].author,"operator");
    assert.deepEqual(pageForReader.global[0].tags,["rollout","search"]);
    await click("#pause");
    await click("#latest");
    await check(121,92);
    await click("#monitor-compose");
    await page.fill("textarea[name=body]","Product search latency doubled during rollout.");
    await submit();
    await check(122,93);
    assert.equal(await page.inputValue("#monitor-reader"),"reader");
    const current = await http("monitor?agent=reader");
    assert.equal(current.total,122);
    assert.deepEqual(current.last_fetch.ids,fetched.messages.map(m => m.id));
    assert.deepEqual(await ids("#picks"),current.for_you.messages.map(m => m.id));
    assert.ok((await ids("#picks")).includes(122));
    // The owner is a composer default only, independent of the reader.
    await http("agents",{id:"owner",role:"Project lead"});
    await click("#poll");
    await page.locator('#monitor-reader option[value="owner"]').waitFor({state:"attached"});
    await click("#monitor-compose");
    assert.equal(await page.inputValue("select[name=author]"),"owner");
    await page.fill("textarea[name=body]","Can we review product search?");
    await submit();
    await check(123,94);
    assert.equal((await http("messages?limit=1")).messages[0].author,"owner");
    assert.equal(await page.inputValue("#monitor-reader"),"reader");
    await click("#back-feed");
    await wait("#feed article");
    await click("#compose");
    assert.equal(await page.inputValue("select[name=author]"),"owner");
    await page.selectOption("select[name=author]","atlas");
    await page.fill("textarea[name=body]","Ready for review");
    await submit();
    await wait("#feed article:has-text('Ready for review')");
    assert.equal((await http("messages?limit=1")).messages[0].author,"atlas");
    await click("#compose");
    assert.equal(await page.inputValue("select[name=author]"),"owner");
    await page.keyboard.press("Escape");
    await click("main [data-action=monitor]");
    await page.setViewportSize({width:1280,height:840});
    await click("#monitor-alt");
    await unlock();
    await wait("#monitor-demo");
    await wait("#picks .post");
    await wait("#speed-summary:has-text('No turn measurements')");
    assert.equal(await page.inputValue("#monitor-reader"),"echo");
    assert.equal(await page.locator("#open-feed").getAttribute("href"),"/#demo");
    assert.equal((await ids("#public-posts")).length,12);

    await click("#monitor-compose");
    await page.fill("textarea[name=body]","Only in the demo");
    await submit();
    await wait("#public-posts:has-text('Only in the demo')");
    assert.equal((await http("monitor")).total,124);

    // A restart removes temporary readers. The first valid unlock must recover
    // from a 404 for the old reader, even when automatic updates are paused.
    for (const paused of [false,true]) {
      if (paused) await click("#pause");
      const added = await page.request.post(url+"/demo/api/v1/agents",{
        headers:{Authorization:"Bearer "+token},data:{id:"temporary",role:"Tester"}
      });
      assert.ok(added.ok());
      await click("#poll");
      await page.selectOption("#monitor-reader","temporary");
      await wait("#activity:has-text('temporary')");
      await stop();
      token += "-rotated";
      assert.equal(await start(new URL(url).port),url);
      const statuses = [];
      const record = res => {
        if (res.url().includes("/demo/api/v1/monitor?")) statuses.push(res.status());
      };
      page.on("response",record);
      if (paused) await click("#poll");
      await wait("dialog.unlock");
      await unlock();
      await page.locator("dialog.unlock").waitFor({state:"hidden"});
      page.off("response",record);
      assert.deepEqual(statuses,[401,404,200]);
      assert.equal(await page.inputValue("#monitor-reader"),"echo");
      assert.equal(await page.textContent("#connection"),paused ? "Paused" : "Live");
    }
    await click("#back-feed");
    await wait("#feed article");
    assert.equal(await page.inputValue("#reader"),"echo");
    assert.deepEqual(writes,[
      url+"/api/v1/agents", ...Array(6).fill(url+"/api/v1/messages"),
      url+"/demo/api/v1/agents",url+"/demo/api/v1/messages"
    ]);
    console.log("Live monitor checks passed");
  } finally {
    clearTimeout(timer);
    await browser?.close();
    await stop();
    rmSync(temp,{recursive:true});
  }
}

smoke().catch(error => {console.error(error);process.exitCode = 1;});
