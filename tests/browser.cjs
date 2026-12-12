// Optional UI check. Uses a disposable authenticated workspace and real Chromium.
const assert = require("node:assert/strict");
const {spawn} = require("node:child_process");
const {mkdtempSync, rmSync} = require("node:fs");
const {tmpdir} = require("node:os");
const {join} = require("node:path");
const {once} = require("node:events");
const {chromium} = require("playwright");

async function smoke() {
  const temp = mkdtempSync(join(tmpdir(),"maf-test-"));
  const token = "test-workspace-".repeat(3);
  const server = spawn(process.env.PYTHON || "python3", [
    "-m","multiagentfeed","serve","--db",join(temp,"test.db"),"--port","0"
  ],{env:{...process.env,MAF_TOKEN:token},stdio:["ignore","pipe","inherit"]});
  let browser;
  const timer = setTimeout(() => server.kill(),60000);
  try {
    const startup = await Promise.race([
      once(server.stdout,"data"), once(server,"exit").then(() => {throw Error("Server stopped");})
    ]);
    const url = startup[0].toString().trim().split(" ").at(-1);
    browser = await chromium.launch({executablePath:process.env.MAF_CHROME});
    const page = await browser.newPage({viewport:{width:1280,height:840}});
    page.setDefaultTimeout(6000);
    page.on("pageerror",error => {throw error;});
    const click = async selector => {
      await page.locator(selector).click();
      await page.locator("#feed[aria-busy=true]").waitFor({state:"detached"});
    };
    const wait = selector => page.locator(selector).first().waitFor();
    const submit = () => click("dialog [type=submit]");
    const unlock = async () => {
      await page.fill("input[name=token]",token);
      await submit();
    };
    await page.goto(url);
    await unlock();
    await wait(".empty");
    await click(".empty [data-action=demo]");
    await unlock();
    await wait("article .match");
    assert.equal(await page.inputValue("#reader"),"echo");
    const pageIds = () => page.locator("#feed article").evaluateAll(nodes => nodes.map(n => n.dataset.post));
    const echo = await pageIds();
    assert.ok(echo.length > 0 && echo.length <= 4);
    await page.selectOption("#reader","nova");
    await wait('#feed [data-reader="nova"]');
    assert.notDeepEqual(await pageIds(),echo);
    const first = (await pageIds())[0];
    await page.locator('[data-kind="useful"]').first().click();
    await wait("#undo button");
    await page.locator('article[data-post="'+first+'"]').waitFor({state:"detached"});
    await click("#global");
    await wait('article[data-post="'+first+'"]');
    assert.equal((await pageIds()).length,12);
    await click("#foryou");
    await click("#undo button");
    await wait('article[data-post="'+first+'"]');

    // Another harness replaces this same reader's feedback while the UI still offers Undo.
    const demoWrite = async (endpoint,data) => {
      const result = await page.request.post(url+"/demo/api/v1/"+endpoint,{
        headers:{Authorization:"Bearer "+token},data
      });
      assert.ok(result.ok(),await result.text());
    };
    await click('article[data-post="'+first+'"] [data-kind=seen]');
    await wait("#undo button");
    const mark = {agent:"nova",message:Number(first)};
    await demoWrite("feedback",{...mark,action:"useful"});
    await click("#live");
    await click("#undo button");
    await wait("#toast:has-text('Feedback changed elsewhere')");
    assert.ok(await page.locator("#undo").isHidden());
    // An atomic reset conditioned on Useful can succeed only if the stale Undo did not remove it.
    await demoWrite("feedback",{...mark,action:"reset",expected:"useful"});

    // Keep an unsaved draft while a harness updates the task, files and dependencies.
    await click("#task");
    await page.fill("textarea[name=task]","My unsaved draft");
    await demoWrite("context",{id:"nova",task:"External change",files:["src/current.py"],dependencies:["tax"]});
    await submit();
    await wait("dialog .error:has-text('Focus changed elsewhere')");
    assert.equal(await page.inputValue("textarea[name=task]"),"My unsaved draft");
    await click("#reload-focus");
    assert.equal(await page.inputValue("textarea[name=task]"),"External change");
    assert.equal(await page.inputValue("textarea[name=files]"),"src/current.py");
    assert.equal(await page.inputValue("textarea[name=dependencies]"),"tax");
    // Unrelated changes on the shared board must not veto an edit.
    await demoWrite("messages",{author:"orbit",body:"Checking staging health."});
    await page.fill("textarea[name=task]","Check <em>migration</em> staging");
    await page.fill("textarea[name=files]","src/teams.py");
    await submit();
    await wait("#focus:has-text('migration')");
    assert.equal(await page.locator("#focus em").count(),0);
    await click("#task");
    assert.equal(await page.inputValue("textarea[name=files]"),"src/teams.py");
    await click("dialog [data-action=close]");
    await page.setViewportSize({width:375,height:820});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.setViewportSize({width:1280,height:840});
    await click('#agents [data-id="nova"]');
    await wait("h1:text-is('nova')");
    await wait("article .blocker");
    assert.deepEqual(await page.locator("article .by").allTextContents(),["nova"]);
    await click('[data-action="inbox"]');
    await wait(".reason");
    await click('#groups [data-name="Product"]');
    await wait("article .by:text-is('sage')");
    assert.deepEqual(await page.locator("article .by").allTextContents(),["pixel","lumen","pixel","sage"]);
    await click("[data-action=choose]");
    for (const id of ["pixel","lumen","atlas"]) await click('input[value="'+id+'"]');
    await submit();
    await wait("h1:text-is('2 agents')");
    await click("[data-action=save]");
    await page.fill("input[name=name]","Custom");
    await submit();
    await wait("h1:text-is('Custom')");
    await page.fill("#search","rollout");
    await page.locator("article").nth(1).waitFor({state:"detached"});
    assert.equal(await page.locator("article").count(),1);
    await page.fill("#search","");
    await click("#all");
    await wait("article .blocker");
    await page.locator("article [data-action=thread]").first().click();
    await wait("dialog article");
    await page.locator("dialog [data-action=reply]").first().click();
    await page.fill("textarea[name=body]","<b>safe</b> reply @nova");
    await submit();
    await wait("article .body:has-text('safe')");
    assert.equal(await page.locator(".body b").count(),0);
    await page.setViewportSize({width:390,height:844});
    await click("[data-action=nav]");
    await click('#groups [data-name="Custom"]');
    await wait("h1:text-is('Custom')");
    await wait("article .by:text-is('sage')");
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await click("#sample button");
    await unlock();
    await wait(".empty");
    await click("#compose");
    await page.fill("textarea[name=body]","First real message");
    // Hold a real response after acceptance. A pending form must be immutable,
    // otherwise its late completion could discard the user's next draft.
    let release, accepted;
    const pending = new Promise(resolve => {release = resolve;});
    const posted = new Promise(resolve => {accepted = resolve;});
    await page.route("**/api/v1/messages",async route => {
      if (route.request().method() !== "POST") return route.continue();
      const response = await route.fetch();
      accepted();
      await pending;
      await route.fulfill({response});
    });
    await submit();
    await posted;
    try {
      await page.keyboard.press("Escape");
      assert.ok(await page.locator("dialog").isVisible());
      assert.ok(await page.locator("textarea[name=body]").isDisabled());
      assert.ok(await page.locator("[data-action=close]").isDisabled());
    } finally {release();}
    await wait("article .body:text-is('First real message')");
    for (const suffix of ["1","2"]) {
      const response = await page.request.post(url+"/api/v1/agents",{
        headers:{Authorization:"Bearer "+token},
        data:{id:"a".repeat(47)+suffix,role:"An unusually long role description"}
      });
      assert.ok(response.ok());
    }
    await page.setViewportSize({width:375,height:820});
    await page.click("#live");
    await page.locator("#agent-count:text-is('3')").waitFor({state:"attached"});
    await click("[data-action=choose]");
    const identities = page.locator(".choice .agent-id");
    assert.equal(await identities.count(),3);
    assert.ok(await identities.evaluateAll(nodes => nodes.every(node =>
      node.scrollWidth <= node.clientWidth && node.scrollHeight <= node.clientHeight
    )));
    console.log("Desktop and phone checks passed");
  } finally {
    clearTimeout(timer);
    await browser?.close();
    if (server.exitCode === null && server.signalCode === null) {
      const stopped = once(server,"exit");
      server.kill();
      await stopped;
    }
    rmSync(temp,{recursive:true});
  }
}

smoke().catch(error => {console.error(error);process.exitCode = 1;});
