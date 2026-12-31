const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
(async () => {
  const browser = await chromium.launch({
    channel: process.env.BROWSER || "chrome",
    headless: true,
  });
  try {
    const p = await browser.newPage({ locale: "ru-RU" });
    p.setDefaultTimeout(5000);
    const errors = [];
    p.on("pageerror", (err) => errors.push(err.message));
    await p.goto(process.argv[2]);
    const click = (name) =>
      p.getByRole("button", { name, exact: true }).first().click();
    await p.locator("input").fill("Тест");
    await click("Создать сессию");
    const card = p.locator(".game").filter({ hasText: "Проверка модуля" });
    await card.click();
    await p.getByText("Дважды нажмите кнопку", { exact: false }).waitFor();
    await click("Начать игру");
    await click("Нажать");
    await p.getByText("Нажатие принято").waitFor();
    await p.getByText("Мои нажатия: 1 / Всего: 1").waitFor();
    assert.equal(
      await p
        .locator(".card span")
        .evaluate((n) => getComputedStyle(n).display),
      "block",
    );
    await p.reload();
    await p.getByText("Мои нажатия: 1 / Всего: 1").waitFor();
    await click("Нажать");
    await click("В лобби");
    assert.equal(await p.locator(".player strong").textContent(), "1");
    await p.route("**/frontend/index.js*", (r) =>
      r.fulfill({
        contentType: "text/javascript",
        body: "export function mount(){throw Error('fixture')}",
      }),
    );
    await p.reload();
    await card.click();
    await click("Начать игру");
    await p.getByRole("alert").waitFor();
    await p.unroute("**/frontend/index.js*");
    await click("Повторить");
    await click("Нажать");
    await click("Остановить игру");
    await click("Подтвердить");
    await card.waitFor();
    await p.route("**/frontend/index.js*", (r) =>
      r.fulfill({
        contentType: "text/javascript",
        body: `export function mount(root,{ui}) {
        const board=ui.drawingBoard(points=>root.dataset.stroke=points.length)
        board.set([[[0,0],[1,1]]])
        const status=ui.element("output")
        return {update({participants,participantScores,spectator}){
          if(spectator||participants.length!==1||Object.keys(participantScores).length!==1)throw Error("bad roster")
          root.replaceChildren(ui.playerPicker(participants,id=>status.textContent="picked"),
            ui.vote(["Vote"],i=>status.textContent="vote "+i),ui.teams([{name:"Team",players:participants}]),
            ui.hand(["back","hearts-a"],i=>status.textContent="card "+i),
            ui.secretCard("Private"),status,board.node)
        }}
      }`,
      }),
    );
    await p.reload();
    await card.click();
    await click("Начать игру");
    const output = p.locator(".board output");
    await p.locator(".board .choices button").first().click();
    assert.equal(await output.textContent(), "picked");
    await click("Vote");
    assert.equal(await output.textContent(), "vote 0");
    assert.equal(await p.locator(".board .teams li").textContent(), "Тест");
    await p.locator(".hand button").nth(1).click();
    assert.equal(await output.textContent(), "card 1");
    await click("Показать секрет");
    assert.equal(await p.locator(".secret p").textContent(), "Private");
    await click("Скрыть");
    assert.equal(await p.locator(".secret p").textContent(), "");
    const canvas = p.locator(".board canvas");
    await canvas.scrollIntoViewIfNeeded();
    const { x, y } = await canvas.boundingBox();
    await p.mouse.move(x + 8, y + 8);
    await p.mouse.down();
    await p.mouse.move(x + 55, y + 25, { steps: 5 });
    await p.mouse.up();
    await p.locator(".board [data-stroke]").waitFor();
    assert.deepEqual(errors, []);
    console.log("Module from documentation: PASS");
  } finally {
    await browser.close();
  }
})().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
