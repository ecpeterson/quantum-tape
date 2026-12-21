// A release must run the paper simulator without a server or network.
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

(async () => {
  const browser = await chromium.launch({channel:process.env.CHROME_CHANNEL || undefined});
  try {
    const page = await browser.newPage({offline:true});
    const errors = [];
    page.on("pageerror", err => errors.push(err.message));
    page.on("request", req => {
      if (/^https?:/.test(req.url())) errors.push(req.url());
    });
    await page.goto(pathToFileURL("build/index.html").href);
    assert.equal(await page.getAttribute("#pythonRuntime", "data-offline"), "true");
    await page.fill("#simSeed", "341");
    await page.click("#simRun");
    await page.waitForFunction(() => {
      const status = document.querySelector("#simStatus");
      return status.classList.contains("danger") || status.textContent.includes("recoveries");
    }, undefined, {timeout:90000});
    const status = await page.textContent("#simStatus");
    assert.match(status, /Seed 341.*recoveries/);
    await page.click("#gridLens");
    await page.waitForFunction(() => mode === "grid");
    assert.deepEqual(errors, []);
    console.log("Offline paper simulator ran seed 341 and opened the teleportation grid");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
