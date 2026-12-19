const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("./test_runtime/node_modules/playwright-core");

const game = path.resolve(process.argv[2] || path.join(__dirname, "../game"));
const capture = process.argv[3];
const entry = pathToFileURL(path.join(game, "index.html")).href;
const saveKey = "vn_engine_autosave_v1:project:propavshaya_kartina_v1";
const endingKey = "vn:user:propavshaya_kartina_v1:ending:";
const firstLine = "Вода сбегает с моего зонта";

async function run(browser) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, reducedMotion: "reduce" });
  const errors = [];
  const internetRequests = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.route(/^https?:\/\//, route => {
    internetRequests.push(route.request().url());
    return route.abort();
  });
  const menu = page.locator("#start-menu");
  const caption = page.locator("#textBox");
  const action = name => menu.locator('[data-action="' + name + '"]:visible');
  const dialog = menu.locator("#menu-confirm");
  const getSave = () => page.evaluate(key => localStorage.getItem(key), saveKey);
  const waitText = prefix => page.waitForFunction(value =>
    document.querySelector("#textBox").textContent.startsWith(value), prefix);
  const screenshot = async name => {
    if (!capture) return;
    await page.evaluate(async () => {
      await document.fonts.ready;
      await document.querySelector("#vn-user-root").shadowRoot.querySelector(".menu-art img").decode();
    });
    await page.screenshot({ path: path.join(capture, name + ".png"), animations: "disabled" });
  };

  await page.goto(entry);
  await menu.waitFor();
  await waitText(firstLine);
  assert.equal(await action("continue").count(), 0);
  assert.equal(await page.locator("#app").evaluate(app => app.inert), true);
  await screenshot("menu-desktop-fresh");
  await page.waitForTimeout(2220);
  assert.equal(await getSave(), null, "Waiting at the start menu must not create an autosave");
  await page.reload();
  await menu.waitFor();
  assert.equal(await getSave(), null, "Reloading an untouched menu must not create an autosave");

  const fontSize = () => page.locator("#dialog").evaluate(node => parseFloat(getComputedStyle(node).fontSize));
  const initialFont = await fontSize();
  await action("settings").click();
  await menu.locator("#menu-volume").focus();
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  assert.equal(await page.locator("#volume").inputValue(), "1");
  assert.equal(await menu.locator("#menu-volume-value").textContent(), "1%");
  await menu.getByRole("button", { name: "Крупный" }).click();
  assert.ok(await fontSize() > initialFont * 1.15);
  await screenshot("menu-settings");
  if (await page.evaluate(() => document.fullscreenEnabled)) {
    await menu.locator("#menu-fullscreen").click();
    await page.waitForFunction(() => document.fullscreenElement === document.documentElement);
    await menu.locator("#menu-fullscreen").click();
    await page.waitForFunction(() => document.fullscreenElement === null);
  }
  await page.keyboard.press("Escape");
  await action("about").click();
  assert.deepEqual(await menu.locator(".authors li").allTextContents(), ["Мария Прохоренко", "Дмитрий Сухобаевский"]);
  await screenshot("menu-about");
  await action("home").click();
  await action("endings").click();
  assert.equal(await menu.locator("#ending-count").textContent(), "Открыто 0 из 8");
  assert.equal(await menu.locator("#ending-list li").count(), 8);
  assert.equal(await menu.locator("#ending-list [data-open]").count(), 0);
  await action("home").click();

  await action("new").click();
  await menu.waitFor({ state: "hidden" });
  await waitText(firstLine);
  const first = await caption.textContent();
  for (let attempt = 0; attempt < 4 && await caption.textContent() === first; attempt += 1) {
    await page.locator("#dialog").click();
    await page.waitForTimeout(290);
  }
  const advanced = await caption.textContent();
  assert.ok(advanced && advanced !== first);
  await page.locator("#btnMainMenu").click();
  await menu.waitFor();
  await action("continue").click();
  assert.equal(await caption.textContent(), advanced);
  await page.reload();
  await menu.waitFor();
  await action("continue").waitFor();
  assert.equal(await page.locator("#volume").inputValue(), "1");
  assert.equal(await page.locator("#app").getAttribute("data-reading-size"), "large");
  assert.equal(await caption.textContent(), advanced);
  const save = await getSave();
  assert.ok(save);
  await screenshot("menu-desktop-saved");

  await action("new").click();
  await dialog.waitFor();
  await dialog.getByRole("button", { name: "Отмена" }).click();
  await dialog.waitFor({ state: "hidden" });
  assert.equal(await getSave(), save);
  assert.equal(await caption.textContent(), advanced);

  const choiceSelector = "#choices:not(.hidden) .choiceBtn";
  await page.evaluate(({ key, raw }) => {
    const scene = window.STORY.scenes.find(item => item.actions.some(action => action.type === "choice"));
    const actionIndex = scene.actions.findIndex(action => action.type === "choice");
    localStorage.setItem(key, JSON.stringify({
      ...JSON.parse(raw), sceneId: scene.id, actionIndex, waitingNext: true, nextLocked: false
    }));
  }, { key: saveKey, raw: save });
  await page.reload();
  await menu.waitFor();
  await action("continue").click();
  await page.locator(choiceSelector).first().waitFor();
  assert.ok(await page.evaluate(selector => document.activeElement.matches(selector), choiceSelector));
  await page.locator("#btnMainMenu").click();

  // The slot comes from the live engine. Jumping only its cursor here exercises every final line through the normal restore path.
  const finalScenes = await page.evaluate(() => window.STORY.scenes
    .filter(scene => /^E[1-8]$/.test(scene.id))
    .map(scene => {
      const index = scene.actions.findLastIndex(action => action.type === "text");
      return { id: scene.id, index, line: scene.actions[index].text };
    }));
  assert.equal(finalScenes.length, 8);
  await page.evaluate(({ key, raw }) => {
    localStorage.setItem(key, JSON.stringify({ ...JSON.parse(raw), sceneId: "E8", actionIndex: 0, waitingNext: false }));
  }, { key: saveKey, raw: save });
  await page.reload();
  await menu.waitFor();
  await action("endings").click();
  assert.equal(await menu.locator("#ending-list [data-open]").count(), 0);
  await action("home").click();

  for (const ending of finalScenes) {
    await page.evaluate(({ key, raw, ending }) => {
      localStorage.setItem(key, JSON.stringify({
        ...JSON.parse(raw), sceneId: ending.id, actionIndex: ending.index, waitingNext: true, nextLocked: false
      }));
    }, { key: saveKey, raw: save, ending });
    await page.reload();
    await menu.waitFor();
    await waitText(ending.line);
    await page.waitForFunction(key => localStorage.getItem(key) === "1", endingKey + ending.id);
    await action("endings").click();
    assert.ok((await menu.locator("#ending-list li[data-open]").allTextContents())
      .some(text => text.includes(ending.line.split(". ")[0])));
    await action("home").click();
  }

  await action("endings").click();
  assert.equal(await menu.locator("#ending-count").textContent(), "Открыто 8 из 8");
  await action("home").click();
  await action("new").click();
  await dialog.getByRole("button", { name: "Начать заново" }).click();
  await menu.waitFor({ state: "hidden" });
  await waitText(firstLine);
  await page.reload();
  await menu.waitFor();
  await action("endings").click();
  assert.equal(await menu.locator("#ending-count").textContent(), "Открыто 8 из 8");
  await screenshot("menu-endings");

  await page.setViewportSize({ width: 390, height: 844 });
  await screenshot("menu-endings-mobile");
  await action("home").click();
  assert.equal(await menu.evaluate(panel => panel.scrollWidth), 390);
  await screenshot("menu-mobile");

  await page.goto(entry + "?scene=s01");
  await waitText(firstLine);
  assert.equal(await page.locator("#start-menu").count(), 0, "A direct engine scene link bypasses the menu");
  assert.deepEqual(errors, []);
  assert.deepEqual(internetRequests, []);
  await page.close();
}

(async () => {
  if (capture) fs.mkdirSync(capture, { recursive: true });
  const browser = await chromium.launch({
    executablePath: "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    headless: true
  });
  try {
    await run(browser);
    console.log("Menu verified offline: fresh launch, autosave, restart, settings, all eight endings, and direct scene launch.");
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
