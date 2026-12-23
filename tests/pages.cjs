// Serve the site at its README URLs without reaching the live deployment.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const {chromium} = require("playwright");

const root = "https://ecpeterson.github.io/quantum-tape/";
const walking = root + "walking-lake.html";
const files = new Map([[root, "index.html"], [walking, "walking-lake.html"]]);
const readme = fs.readFileSync("README.md", "utf8");
assert.deepEqual(fs.readdirSync("dist").sort(), [...files.values()]);
for (const [url, name] of files) {
  assert.ok(readme.includes("](" + url + ")"), "Missing README link to " + url);
  const prefix = fs.readFileSync("dist/" + name).subarray(0, 1024).toString();
  assert.ok(prefix.includes('<meta charset="utf-8">'));
}

(async () => {
  const browser = await chromium.launch({channel:process.env.CHROME_CHANNEL || undefined});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.route(/^https?:/, route => {
      const url = route.request().url().split("#")[0];
      const file = files.get(url);
      if (!file) {
        errors.push("Unexpected request to " + url);
        return route.abort();
      }
      return route.fulfill({path:"dist/" + file, contentType:"text/html"});
    });
    const active = () => page.textContent("#machines [aria-current=page]");
    await page.goto(root);
    assert.equal(await active(), "Paper companion");
    assert.match(await page.title(), /Quantum Tape Machine/);
    assert.equal(await page.getAttribute("#pythonRuntime", "data-offline"), "true");
    await page.fill("#simSeed", "341");
    await page.click("#simRun");
    await page.waitForFunction(() => {
      const status = document.querySelector("#simStatus");
      return status.classList.contains("danger") || status.textContent.includes("recoveries");
    }, undefined, {timeout:90000});
    assert.match(await page.textContent("#simStatus"), /Seed 341.*recoveries/);

    await page.click('#machines a[href="walking-lake.html"]');
    const ready = at => page.waitForFunction(id => document.body.dataset.ready?.startsWith(id), at);
    await ready("tht/6328/");
    assert.equal(await page.getAttribute("#download", "download"), "fixed-y-tht.lake");
    assert.match(await page.innerText("#heading"), /V2 at V\[7\]/);
    const bridge = readme.match(/\[Step through two faults\]\(([^)]+)\)/)[1];
    await page.goto(bridge);
    await page.reload();
    await ready("carry/201383/");
    assert.equal(await page.getAttribute("#download","download"), "handoff.lake");
    assert.equal(await active(), "Walking surface code");
    assert.match(await page.title(), /Quantum Tape Machine/);
    assert.equal(page.url().split("#")[0], walking);
    assert(await page.isVisible("#portBoard"));
    await page.click("#portExample");
    await ready("retry/422560/");
    assert.match(await page.innerText("#portRoutes"),/W5 @ W\[0\]/);
    const cue = readme.match(/\[Open the walking viewer at the fault\]\(([^)]+)\)/)[1];
    assert.equal(cue.split("#")[0], walking);
    await page.goto(cue);
    await page.reload();
    await ready("dirRaw/2935/");
    await page.selectOption("#run", "retry");
    await ready("retry/");
    assert.equal(await page.getAttribute("#download", "download"), "handoff.lake");
    await page.setViewportSize({width:320,height:852});
    assert.ok(await page.evaluate(() => document.body.scrollWidth <= innerWidth));
    await page.click('#machines a[href="./"]');
    assert.equal(await active(), "Paper companion");
    assert.equal(page.url().split("#")[0], root);
    assert.deepEqual(errors, []);
    console.log("Verified the Pages URLs, live Python, fixed Y, fault cue, retry and cross-navigation");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
