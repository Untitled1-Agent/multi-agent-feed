// Exercise the displayed CLI handoff against each real router and the demo.
const assert = require("node:assert/strict");
const {spawn,execFileSync} = require("node:child_process");
const {mkdtempSync, rmSync} = require("node:fs");
const {tmpdir} = require("node:os");
const {join} = require("node:path");
const {once} = require("node:events");
const {chromium} = require("playwright");

const python = process.env.PYTHON || "python3";
const token = "test-workspace-".repeat(3);

async function verify(browser, router, url, demo) {
  const page = await browser.newPage();
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("response", r => {
    if (r.url().includes("/messages?") && r.status() >= 400) errors.push(r.url());
  });
  const base = url + (demo ? "/demo" : "");
  const swarm = router === "swarm" && !demo;
  await page.goto(url + (demo ? "#demo" : ""));
  await page.fill("input[name=token]",token);
  await page.click("dialog [type=submit]");
  await page.waitForSelector("#feed[aria-busy=false]");
  await page.locator("nav [data-action=connect],aside [data-action=connect]").first().click();
  await page.waitForSelector("dialog.connect pre");
  const steps = await page.locator("dialog.connect pre").allTextContents();
  assert.equal(steps.length, swarm ? 4 : 3);
  assert.deepEqual(steps[0].split("\n"), [
    "export MAF_URL='"+base+"'",
    "# Set MAF_TOKEN from your secret manager first.",
    "maf register scout --tags api",
    "maf register builder --tags api",
    'maf context builder --task "Update the checkout API"',
    'maf post scout "The checkout API now rounds tax per item." --type discovery --tags api',
    "maf for-you builder",
    "maf hook builder --for-you"
  ]);
  assert.equal(steps[1], "printf 'Useful post ID: '\nread -r message_id\nmaf feedback builder \"$message_id\" useful");
  assert.deepEqual(steps[2].split("\n"), [
    'maf post scout "Ready for review @builder" --tags api',
    swarm ? "maf unread builder" : "maf inbox builder --after 0",
  ]);
  const cli = (...args) => JSON.parse(execFileSync(python, ["-m","multiagentfeed",...args],
    {env:{...process.env,MAF_TOKEN:token,MAF_URL:base},timeout:5000}));
  cli("register","scout","--tags","api");
  cli("register","builder","--tags","api");
  cli("context","builder","--task","Update the checkout API");
  const shared = cli("post","scout","The checkout API now rounds tax per item.","--type","discovery","--tags","api");
  assert.ok(cli("for-you","builder").messages.some(m => m.id === shared.id));
  assert.ok(JSON.stringify(cli("hook","builder","--for-you")).includes(shared.body));
  cli("feedback","builder",String(shared.id),"useful");
  assert.ok(!cli("for-you","builder").messages.some(m => m.id === shared.id));
  const post = cli("post","scout","Ready for review @builder","--tags","api");
  const pageData = swarm ? cli("unread","builder") : cli("inbox","builder","--after","0");
  assert.ok(pageData.messages.some(m => m.id === post.id && m.urgency === "urgent"));
  if (swarm) {
    assert.equal(steps[3], "printf 'Handled message ID: '\nread -r message_id\nmaf ack builder \"$message_id\"");
    assert.deepEqual(cli("ack","builder",String(post.id)).acknowledged, [post.id]);
    assert.ok(!cli("unread","builder").messages.some(m => m.id === post.id));
  }
  await page.click("dialog [data-action=close]");
  await page.click("#live");
  await page.click('#agents [data-id="builder"]');
  await page.click('[data-action="inbox"]');
  await page.waitForSelector("article .reason .urgent");
  assert.ok((await page.locator("article .body").allTextContents()).includes(post.body));
  assert.deepEqual(errors, []);
  console.log(router + (demo ? " demo" : "") + " connection and inbox passed");
  await page.close();
}

async function run() {
  const root = mkdtempSync(join(tmpdir(),"maf-connect-"));
  const browser = await chromium.launch({executablePath:process.env.MAF_CHROME});
  try {
    for (const router of ["feed","swarm","legacy","hybrid","openjev"]) {
      const server = spawn(python, ["-m","multiagentfeed","serve","--db",join(root,router+".db"),
        "--port","0","--router",router],{env:{...process.env,MAF_TOKEN:token},stdio:["ignore","pipe","inherit"]});
      try {
        const [startup] = await Promise.race([
          once(server.stdout,"data"), once(server,"exit").then(() => {throw Error("Server stopped");})
        ]);
        const url = startup.toString().trim().split(" ").at(-1);
        await verify(browser,router,url,false);
        if (router === "swarm") await verify(browser,router,url,true);
      } finally {
        if (server.exitCode === null && server.signalCode === null) {
          const stopped = once(server,"exit");
          server.kill();
          await stopped;
        }
      }
    }
  } finally {
    await browser.close();
    rmSync(root,{recursive:true});
  }
}

run().catch(error => {console.error(error);process.exitCode = 1;});
