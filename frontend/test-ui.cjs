const { chromium } = require("playwright-core"),
  { spawn } = require("node:child_process"),
  assert = require("node:assert");
const ready = require("node:events").once;
const empty = process.argv.includes("--empty");
const server = spawn(
  process.env.PYTHON || "python",
  [
    "-B",
    empty ? "-m" : "-c",
    empty
      ? "app"
      : "from app.main import games; games.games_dir = games.games_dir.parent / 'examples'; from app.__main__ import main; main()",
    "--host",
    "127.0.0.1",
    "--port",
    "18763",
  ],
  { cwd: __dirname + "/..", windowsHide: true },
);
server.stderr.pipe(process.stderr);
let browser;
(async () => {
  await Promise.race([
    ready(server.stdout, "data"),
    ready(server, "exit").then(() => {
      throw Error("Server failed");
    }),
  ]);
  browser = await chromium.launch({
    channel: process.env.BROWSER || "chrome",
    headless: true,
  });
  const open = async (width, height) => {
    const page = await browser.newPage({
      locale: "ru-RU",
      viewport: { width, height },
    });
    page.setDefaultTimeout(4500);
    page.on("pageerror", (e) => {
      console.error(e);
      process.exitCode = 1;
    });
    return page;
  };
  const host = await open(1320, 880),
    guest = await open(390, 844);
  const click = (p, s) =>
    p.getByRole("button", { name: s, exact: true }).first().click();
  const shot = async (p, name) => {
    await p.evaluate(() => document.fonts.ready);
    await p.waitForTimeout(150);
    if (process.env.SHOTS)
      await p.screenshot({
        path: process.env.SHOTS + "/" + name + ".png",
        fullPage: true,
      });
  };
  const url = "http://127.0.0.1:18763/";
  const english = await browser.newPage({
    locale: "de-DE",
    viewport: { width: 390, height: 844 },
  });
  english.setDefaultTimeout(4500);
  await english.goto(url);
  await english.getByText("Games for friends", { exact: true }).waitFor();
  assert.equal(await english.locator("html").getAttribute("lang"), "en");
  await english.locator("input").fill("Лена");
  const prefs = english.locator(".preferences select");
  await prefs.first().selectOption("ocean");
  await prefs.last().selectOption("ru");
  await english.getByText("Игры для друзей", { exact: true }).waitFor();
  assert.equal(await english.locator("input").inputValue(), "Лена");
  await prefs.last().selectOption("en");
  await english.reload();
  await english.locator(".avatars img").first().waitFor();
  assert.equal(await prefs.last().inputValue(), "en");
  assert.equal(
    await english.locator("html").getAttribute("data-theme"),
    "ocean",
  );
  assert(
    await english.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await shot(english, "ocean");
  await english.locator("input").fill("Лена");
  await click(english, "Create session");
  await click(english, "Menu");
  await click(english, "About");
  await english.getByText("Translation author").waitFor();
  assert.equal(
    await english
      .locator('.credits a[href="https://github.com/Danko118"]')
      .count(),
    3,
  );
  assert((await english.locator(".credits").innerText()).includes("Ocean"));
  await shot(english, "about-en");
  await click(english, "Close");
  await click(english, "Menu");
  await click(english, "Settings");
  await prefs.last().selectOption("ru");
  await prefs.first().selectOption("midnight");
  await click(english, "Закрыть");
  await click(english, "Меню");
  await click(english, "О проекте");
  await english.getByText("Автор перевода").waitFor();
  assert((await english.locator(".credits").innerText()).includes("Русский"));
  await shot(english, "about-ru");
  await click(english, "Закрыть");
  await click(english, "Меню");
  await click(english, "Настройки");
  await prefs.last().selectOption("auto");
  assert.equal(await english.locator("html").getAttribute("lang"), "en");
  await english.evaluate(() => {
    Object.defineProperty(navigator, "languages", {
      value: ["fr-FR", "ru-RU"],
    });
    window.dispatchEvent(new Event("languagechange"));
  });
  await english.getByText("Настройки профиля", { exact: true }).waitFor();
  assert.equal(await english.locator("html").getAttribute("lang"), "ru");
  await click(english, "Закрыть");
  await click(english, "Завершить сессию");
  await click(english, "Подтвердить");
  await english.getByText("Новая вечеринка").waitFor();
  await english.close();
  if (empty) {
    await host.goto(url);
    assert.deepEqual(
      await (await host.request.get(url + "api/games")).json(),
      [],
    );
    await host.locator("input").fill("Danko");
    await click(host, "Создать сессию");
    await host.getByText("Игры пока не установлены").waitFor();
    await host.setViewportSize({ width: 320, height: 680 });
    await host.locator(".emptyLibrary summary").click();
    await host.getByText("Перед перезапуском", { exact: false }).waitFor();
    assert(await host.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await shot(host, "empty-mobile");
    await host.setViewportSize({ width: 1320, height: 880 });
    await shot(host, "empty-desktop");
    await click(host, "Режим ТВ");
    const code = await host.getByLabel("Код ТВ").inputValue();
    await guest.goto(url + "?tv=" + code);
    await guest.getByText("Ждём начала игры").waitFor();
    await click(host, "Закрыть");
    await click(host, "Завершить сессию");
    await click(host, "Подтвердить");
    await host.getByText("Новая вечеринка").waitFor();
    console.log("Empty lobby and TV: PASS");
    return;
  }
  const network = await (await host.request.get(url + "api/network")).json();
  assert.equal(network.port, 18763);
  assert.equal(network.mdns, "local_only");
  assert.equal(network.domain, null);
  await host.route("**/api/network", (route) =>
    route.fulfill({
      json: {
        port: 8082,
        primary: "192.168.1.12",
        domain: "fun-2.local",
        mdns: "active",
        interfaces: [
          { ip: "192.168.1.12", name: "Wi-Fi" },
          { ip: "10.10.1.1", name: "Ethernet" },
        ],
      },
    }),
  );
  await host.goto(url);
  await host.locator(".avatars img").first().waitFor();
  await shot(host, "entry");
  await host.locator("input").fill("Danko");
  await click(host, "Создать сессию");
  await host.locator(".player").waitFor();
  await click(host, "Пригласить друзей");
  const link = await host.locator("dialog input").inputValue();
  assert.equal(new URL(link).host, "192.168.1.12:8082");
  assert.deepEqual([...new URL(link).searchParams.keys()], ["join"]);
  await shot(host, "invite");
  await click(host, "Увеличить QR-код");
  await host.locator(".qr-large").waitFor();
  await click(host, "Свернуть QR-код");
  await click(host, "Имя в сети");
  assert.equal(
    new URL(await host.locator("dialog input").inputValue()).host,
    "fun-2.local:8082",
  );
  await click(host, "IP-адрес");
  await host.locator("dialog select").selectOption("10.10.1.1");
  assert.equal(
    new URL(await host.locator("dialog input").inputValue()).host,
    "10.10.1.1:8082",
  );
  await click(host, "Закрыть");
  await click(host, "Настройки комнаты");
  await host.locator("dialog input").first().fill("Пятничная вечеринка");
  await host.getByLabel("Максимум игроков").fill("8");
  await host.getByLabel("Подтверждать новых игроков").check();
  await shot(host, "options9");
  await host.locator(".roomOptions .primary").click();
  await host.getByText("Пятничная вечеринка").waitFor();
  await guest.goto(url + new URL(link).search);
  await guest.locator("input").fill("Арина");
  await click(guest, "Аватар 2");
  await click(guest, "Войти в лобби");
  await guest.locator("output.pin").waitFor();
  const pinGuest = await guest.locator("output.pin").textContent();
  await host.getByText(pinGuest).waitFor();
  await click(host, "Принять");
  await guest.locator(".player").first().waitFor();
  await click(host, "Настройки комнаты");
  await host.getByLabel("Подтверждать новых игроков").uncheck();
  await host.locator(".roomOptions .primary").click();
  await host.locator("dialog").waitFor({ state: "detached" });
  await host.locator(".player").filter({ hasText: "Арина" }).waitFor();
  await click(guest, "Меню");
  await click(guest, "Настройки");
  await click(guest, "Аватар 4");
  await click(guest, "Сохранить");
  await host.locator('.avatar[src*="04-"]').waitFor();
  await guest.reload();
  await guest.locator('.avatar[src*="04-"]').waitFor();
  for (const [name, index] of [
    ["Max", 2],
    ["Katya", 3],
  ]) {
    const buddy = await open(390, 844);
    await buddy.goto(url + new URL(link).search);
    await buddy.locator("input").fill(name);
    await click(buddy, "Аватар " + index);
    await click(buddy, "Войти в лобби");
    await host.getByText(name, { exact: true }).waitFor();
  }
  for (const width of [320, 390, 768, 821, 1024, 1130, 1320]) {
    await host.setViewportSize({ width, height: 880 });
    assert(
      await host.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      "Unexpected overflow at " + width,
    );
  }
  await shot(host, "desktop");
  await click(host, "Режим ТВ");
  const tvcode = await host.getByLabel("Код ТВ").inputValue();
  await click(host, "Закрыть");
  const tv = await open(1440, 810);
  await tv.route("**/api/network", (route) =>
    route.fulfill({
      json: {
        port: 8082,
        primary: "192.168.1.12",
        domain: "fun.local",
        mdns: "active",
        interfaces: [],
      },
    }),
  );
  await tv.goto(url);
  await click(tv, "Режим ТВ");
  await tv.getByLabel("Код ТВ").fill(tvcode);
  await click(tv, "Подключить экран");
  await tv.locator(".tvRanks .row").nth(3).waitFor();
  await shot(tv, "tv9");
  assert.equal(await host.locator(".player").count(), 4);
  await click(host, "Инструменты");
  await host.locator(".game").filter({ hasText: "Кубики" }).click();
  await click(host, "Снять выбор");
  await host.locator(".seatsList label").filter({ hasText: "Арина" }).click();
  await shot(host, "pick92");
  await click(host, "Запустить инструмент");
  await host.getByText("Вы наблюдаете за работой инструмента.").waitFor();
  await click(guest, "Бросить кубики");
  await tv.locator(".dice img").nth(1).waitFor();
  await host.locator(".dice img").nth(1).waitFor();
  await shot(tv, "tvDice92");
  await guest.reload();
  await guest.locator(".dice img").nth(1).waitFor();
  await click(host, "Закрыть инструмент");
  await click(host, "Подтвердить");
  await host.locator(".kindSwitch").waitFor();
  await host.locator(".kindSwitch button").first().click();
  await click(host, "Все игры");
  await host.locator(".star").first().click();
  await shot(host, "catalog9");
  await host.getByLabel("Игроки", { exact: true }).fill("25");
  assert.equal(await host.locator(".libraryCard").count(), 0);
  await click(host, "Очистить фильтры");
  await click(host, "Избранное");
  assert.equal(await host.locator(".libraryCard").count(), 1);
  await click(host, "Избранное");
  await host.getByLabel("Поиск игр").fill("Блиц");
  assert.equal(await host.locator(".libraryCard").count(), 1);
  await click(host, "Лобби");
  await shot(guest, "mobile");
  await host.setViewportSize({ width: 390, height: 844 });
  await shot(host, "hostmobile");
  for (const name of ["Max", "Katya"]) {
    await click(host, "Исключить " + name);
    await click(host, "Подтвердить");
    await host.getByText(name, { exact: true }).waitFor({ state: "detached" });
  }
  await host.locator(".game").filter({ hasText: "Блиц" }).first().click();
  await host.locator("dialog select").selectOption("math");
  await click(host, "Начать игру");
  await tv.locator(".choices button").first().waitFor();
  assert(await tv.locator(".choices button").first().isDisabled());
  await shot(tv, "tvquiz9");
  await tv.reload();
  await tv.getByText("Вопрос 1 из 2").waitFor();
  for (const p of [host, guest])
    await p.locator(".choices button").nth(1).click();
  await host.getByText("Вопрос 2 из 2").waitFor();
  await host.reload();
  await host.getByText("Вопрос 2 из 2").waitFor();
  for (const p of [host, guest])
    await p.locator(".choices button").first().click();
  for (const p of [host, guest]) {
    await click(p, "В лобби");
  }
  await host
    .locator(".game")
    .filter({ hasText: "Жми на кнопку" })
    .first()
    .click();
  await click(host, "Начать игру");
  await click(guest, "Нажать");
  await guest.locator(".board strong").filter({ hasText: /^1$/ }).waitFor();
  await guest.context().setOffline(true);
  await guest.locator(".reconnect").waitFor();
  await guest.context().setOffline(false);
  await guest
    .locator(".reconnect")
    .waitFor({ state: "detached", timeout: 12000 });
  await guest.locator(".board strong").filter({ hasText: /^1$/ }).waitFor();
  await click(guest, "Нажать");
  await guest.locator(".board strong").filter({ hasText: /^2$/ }).waitFor();
  await click(host, "Остановить игру");
  await click(host, "Подтвердить");
  for (const p of [host, guest]) await click(p, "В лобби");
  await tv.getByText("Последняя партия").waitFor();
  await shot(tv, "tvresult9");
  const other = await open(390, 844);
  await other.goto(url + new URL(link).search);
  await other.locator("input").fill("Тимур");
  await click(other, "Войти в лобби");
  await host.locator(".player").filter({ hasText: "Тимур" }).waitFor();
  await click(host, "Сохранить");
  await host.locator("textarea").waitFor();
  const data = await host.locator("textarea").inputValue();
  assert(data.startsWith("FUN1."));
  const download = host.waitForEvent("download");
  await click(host, "Скачать .fun");
  const file = await download;
  assert(file.suggestedFilename().endsWith(".fun"));
  await host.evaluate(() =>
    Object.defineProperty(navigator, "share", {
      configurable: true,
      value: async (d) => (window.testShared = d.text || d.files[0].name),
    }),
  );
  await click(host, "Поделиться");
  await host.getByText("Передано в меню отправки").waitFor();
  assert(await host.evaluate(() => !!window.testShared));
  await shot(host, "save");
  await click(host, "Закрыть");
  await click(host, "Завершить сессию");
  await click(host, "Подтвердить");
  await host.getByText("Новая вечеринка").waitFor();
  await host.reload();
  await click(host, "Загрузить сохранение");
  await host.locator(".savedRow").waitFor();
  await host.locator("input[type=file]").setInputFiles(await file.path());
  await host.locator(".seat").nth(2).waitFor();
  await click(host, "Назад");
  await host.locator("textarea").fill(data);
  await click(host, "Проверить сохранение");
  await host.locator(".seat").nth(2).waitFor();
  await shot(host, "load");
  await click(host, "Создать лобби");
  await host.locator(".player.reserved").nth(1).waitFor();
  assert.notEqual(new URL(host.url()).search, new URL(link).search);
  await click(host, "Пригласить друзей");
  const restoredLink = await host.locator("dialog input").inputValue();
  await click(host, "Закрыть");
  for (const [phone, name] of [
    [guest, "Арина"],
    [other, "Тимур"],
  ]) {
    await phone.goto(url + new URL(restoredLink).search);
    await phone.locator(".seat").filter({ hasText: name }).click();
    await phone.locator("output.pin").waitFor();
    const pin = await phone.locator("output.pin").textContent();
    assert(/^\d{6}$/.test(pin));
    await phone.reload();
    await phone.getByText(pin).waitFor();
    await shot(phone, "seatcode");
    await host
      .locator(".player")
      .filter({ hasText: name })
      .locator(".seatAction")
      .click();
    await host.locator("input.pin").fill(pin);
    await click(host, "Подтвердить код");
    await phone.locator(".player").filter({ hasText: name }).waitFor();
  }
  assert.equal(await host.locator(".player").count(), 3);
  assert.equal(await host.locator(".player.reserved").count(), 0);
  assert.equal(
    await host
      .locator(".player")
      .filter({ hasText: "Арина" })
      .locator("strong")
      .textContent(),
    "5",
  );
  await guest.reload();
  await guest.locator(".player").filter({ hasText: "Арина" }).waitFor();
  await shot(host, "restored");
  for (const [owner, next] of [
    [host, guest],
    [guest, host],
  ]) {
    await click(owner, "Настройки комнаты");
    const select = owner.getByLabel("Новый ведущий");
    await select.selectOption({ label: owner === host ? "Арина" : "Danko" });
    owner.once("dialog", (d) => d.accept());
    await click(owner, "Передать права ведущего");
    await next.getByRole("button", { name: "Настройки комнаты" }).waitFor();
    await next.reload();
    await next.getByRole("button", { name: "Настройки комнаты" }).waitFor();
  }
  await click(guest, "Выйти");
  await click(guest, "Подтвердить");
  await guest.getByText("Новая вечеринка").waitFor();
  await click(host, "Завершить сессию");
  await click(host, "Подтвердить");
  await host.getByText("Новая вечеринка").waitFor();
  console.log("PASS");
})()
  .catch((err) => {
    console.error(err);
    process.exitCode = 1;
  })
  .finally(async () => {
    if (browser) await browser.close();
    server.kill();
  });
