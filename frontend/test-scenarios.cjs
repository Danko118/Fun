const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");
const url = process.argv[2];
const click = (p, name) =>
  p.getByRole("button", { name, exact: true }).first().click();
async function run(browser) {
  const errors = [],
    frames = new Map();
  async function page(width, height) {
    const p = await browser.newPage({
      locale: "ru-RU",
      viewport: { width, height },
    });
    p.setDefaultTimeout(6000);
    p.on("pageerror", (e) => errors.push(e.message));
    frames.set(p, []);
    p.on("websocket", (ws) =>
      ws.on("framereceived", ({ payload }) =>
        frames.get(p).push(JSON.parse(payload)),
      ),
    );
    return p;
  }
  const host = await page(1320, 900),
    tv = await page(1440, 810);
  const guests = await Promise.all([1, 2, 3].map(() => page(390, 844)));
  const players = [host, ...guests],
    all = [...players, tv],
    names = ["Danko", "Арина", "Макс", "Катя"];
  const personal = (p) =>
    frames
      .get(p)
      .map((f) =>
        f.type === "game.private_state" ? f.payload : f.payload?.private_state,
      )
      .filter(Boolean);
  function privacy() {
    for (const p of all) {
      assert(frames.get(p).length);
      for (const f of frames.get(p)) {
        const pub =
          p === tv
            ? f
            : f.type === "game.private_state"
              ? null
              : f.type === "session.snapshot"
                ? f.payload.game_state
                : f.payload;
        assert(
          !/"(role|hand|my_vote|votes|spy|hands)"\s*:/.test(
            JSON.stringify(pub ?? null),
          ),
          "private field in public message",
        );
      }
    }
    for (const p of [host, tv]) assert.equal(personal(p).length, 0);
  }
  await host.goto(url);
  await host.locator("input").fill(names[0]);
  await click(host, "Создать сессию");
  await host.locator(".player").first().waitFor();
  const id = new URL(host.url()).searchParams.get("join");
  assert(id);
  const get = async (path = "") =>
    (await host.request.get(url + "/api/sessions/" + id + path)).json();
  for (const [i, p] of guests.entries()) {
    await p.goto(url + "?join=" + id);
    await p.locator("input").fill(names[i + 1]);
    await click(p, "Войти в лобби");
    await host
      .locator(".player")
      .nth(i + 1)
      .waitFor();
  }
  const room = await get(),
    ids = names.map((n) => room.players.find((p) => p.display_name === n).id);
  await tv.goto(url + "?tv=" + room.tv_code);
  await tv.locator(".tvRanks .row").first().waitFor();
  const history = () => get("/results");
  async function start(name, tool = false, includeHost = false) {
    console.log(name);
    for (const a of frames.values()) a.length = 0;
    await host
      .locator(".kindSwitch button")
      .nth(tool ? 1 : 0)
      .click();
    await host.locator(".game").filter({ hasText: name }).first().click();
    if (!includeHost)
      await host
        .locator(".seatsList label")
        .filter({ hasText: names[0] })
        .click();
    await click(host, tool ? "Запустить инструмент" : "Начать игру");
    await Promise.all(all.map((p) => p.locator(".board").first().waitFor()));
  }
  async function closeTool(before) {
    await click(host, "Закрыть инструмент");
    await click(host, "Подтвердить");
    await host.locator(".kindSwitch").waitFor();
    assert.deepEqual(await history(), before);
  }
  async function result(game, winners) {
    await Promise.all(players.map((p) => click(p, "В лобби")));
    const r = (await history()).results.at(-1);
    assert.equal(r.game_id, game);
    assert.deepEqual(r.winners.slice().sort(), winners.slice().sort());
    assert.deepEqual(
      Object.keys(r.points).sort(),
      ids.slice(game === "relay" ? 0 : 1).sort(),
    );
    for (const [id, n] of Object.entries(r.points))
      assert.equal(n, Number(winners.includes(id)));
  }
  const [a, b, c] = guests;
  const initial = await history();
  await start("Тайное голосование", true);
  const vote = (p, i) => p.locator(".choices button").nth(i).click();
  await vote(a, 0);
  await a.locator(".choices button:disabled").first().waitFor();
  await a.reload();
  await a.locator(".choices button:disabled").first().waitFor();
  assert.equal(personal(a).at(-1).my_vote, 0);
  await vote(b, 1);
  await tv.getByText("2 / 3", { exact: true }).waitFor();
  assert(frames.get(tv).every((f) => !f.game_state?.tally));
  await vote(c, 0);
  await tv.getByText("Парк · 2 / Кино · 1").waitFor();
  for (const [i, p] of guests.entries()) {
    const votes = personal(p)
      .map((s) => s.my_vote)
      .filter((v) => v != null);
    assert(votes.every((v) => v === i % 2));
  }
  privacy();
  await closeTool(initial);
  await start("Старшая карта");
  const cards = (p) => p.locator(".hand button");
  await Promise.all(guests.map((p) => cards(p).nth(1).waitFor()));
  const hands = guests.map((p) => personal(p).at(-1).hand);
  assert.equal(new Set(hands.flat()).size, 6);
  await b.reload();
  await cards(b).nth(1).waitFor();
  await tv.locator(".hand img[src$='back.svg']").nth(2).waitFor();
  for (const p of [a, b]) await cards(p).first().click();
  await tv.getByText("2 / 3", { exact: true }).waitFor();
  for (const p of [tv, host])
    for (const card of hands.flat())
      assert(!JSON.stringify(frames.get(p)).includes('"' + card + '"'));
  await cards(c).first().click();
  await tv.locator(".hand img:not([src$='back.svg'])").nth(2).waitFor();
  assert(
    await tv.locator(".hand img").evaluateAll(async (imgs) => {
      await Promise.all(imgs.map((img) => img.decode()));
      return imgs.every((img) => img.naturalWidth > 0);
    }),
  );
  assert.deepEqual(
    frames.get(tv).at(-1).game_state.cards,
    hands.map((h) => h[0]),
  );
  for (const [i, p] of guests.entries())
    for (const data of personal(p)) assert.deepEqual(data.hand, hands[i]);
  privacy();
  const ranks = hands.map((h) => Number(h[0].split("-")[1]));
  await click(a, "Подвести итоги");
  await result(
    "hands",
    ids.slice(1).filter((_, i) => ranks[i] === Math.max(...ranks)),
  );
  await start("Найди шпиона");
  async function reveal(p) {
    await click(p, "Показать секрет");
    return p.locator(".secret p").textContent();
  }
  const roles = await Promise.all(guests.map(reveal));
  assert.deepEqual(roles.slice().sort(), ["Агент", "Агент", "Шпион"]);
  const spy = roles.indexOf("Шпион");
  await guests[spy].reload();
  assert.equal(await reveal(guests[spy]), "Шпион");
  for (const p of guests)
    await p
      .locator(".board .choices button")
      .filter({ hasText: names[spy + 1] })
      .click();
  await result(
    "roles",
    ids.slice(1).filter((_, i) => i !== spy),
  );
  for (const [i, p] of guests.entries()) {
    assert(personal(p).length);
    assert(personal(p).every((s) => s.role === (i === spy ? "spy" : "agent")));
  }
  privacy();
  const before = await history();
  await start("Общий рисунок", true);
  const canvas = (p) => p.locator(".board canvas");
  const pixels = (p) => canvas(p).evaluate((c) => c.toDataURL());
  const count = (p, n) =>
    p.locator(".board output").getByText(String(n), { exact: true }).waitFor();
  async function draw(p) {
    const el = canvas(p);
    await el.scrollIntoViewIfNeeded();
    const { x, y, width, height } = await el.boundingBox();
    for (const [i, [u, v]] of [
      [2, 5],
      [5, 2],
      [8, 5],
      [8, 8],
      [2, 8],
      [2, 5],
      [8, 5],
    ].entries()) {
      await p.mouse.move(x + (width * u) / 10, y + (height * v) / 10, {
        steps: i ? 5 : 1,
      });
      if (!i) await p.mouse.down();
    }
    await p.mouse.up();
  }
  await count(a, 0);
  const blank = await pixels(a);
  await draw(b);
  await draw(a);
  await Promise.all(all.map((p) => count(p, 1)));
  const drawn = await pixels(a);
  assert(drawn !== blank);
  for (const p of [tv, b]) {
    await p.reload();
    await count(p, 1);
  }
  for (const p of all) assert((await pixels(p)) === drawn, "canvas differs");
  privacy();
  await closeTool(before);
  await start("Эстафета", false, true);
  await tv.locator(".teams li").nth(3).waitFor();
  assert(await b.getByRole("button", { name: "Передать" }).isDisabled());
  await click(host, "Передать");
  await click(b, "Передать");
  await result("relay", [ids[0], ids[2]]);
  assert.equal((await history()).results.length, 3);
  assert.deepEqual(errors, []);
  await Promise.all(all.map((p) => p.goto("about:blank")));
  console.log("Five scenarios: PASS");
}
(async () => {
  const browser = await chromium.launch({
    channel: process.env.BROWSER || "chrome",
    headless: true,
  });
  try {
    await run(browser);
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
