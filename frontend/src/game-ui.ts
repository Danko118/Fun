import { ui, format } from "./locale";
import type { Player } from "./api";

function element(tag: string, text = "", className = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}
function button(label: string, click: () => void, disabled = false) {
  const node = document.createElement("button");
  node.type = "button";
  node.textContent = label;
  node.disabled = disabled;
  node.onclick = click;
  return node;
}
function choices(
  items: string[],
  choose: (index: number) => void,
  selected: number | null = null,
  disabled = false,
) {
  const node = element("div", "", "choices");
  items.forEach((text, i) => {
    const option = button(text, () => choose(i), disabled);
    option.setAttribute("aria-pressed", String(selected === i));
    node.append(option);
  });
  return node;
}
function scores(players: Player[], totals: Record<string, number>) {
  const row = element("div", "", "scores");
  for (const player of players) {
    if (!(player.id in totals)) continue;
    const chip = element("span", player.display_name + " ");
    chip.append(element("b", String(totals[player.id])));
    row.append(chip);
  }
  return row;
}
function card(title: string, ...children: Node[]) {
  const node = element("section", "", "card");
  node.append(element("h3", title), ...children);
  return node;
}
function vote(
  options: string[],
  cast: (i: number) => void,
  selected: number | null = null,
  disabled = false,
) {
  return choices(options, cast, selected, disabled || selected !== null);
}
function playerPicker(
  players: Player[],
  pick: (id: string) => void,
  selected?: string,
) {
  return choices(
    players.map((p) => p.display_name),
    (i) => pick(players[i].id),
    players.findIndex((p) => p.id === selected),
  );
}
function teams(groups: { name: string; players: Player[] }[]) {
  const box = element("div", "", "teams");
  for (const group of groups) {
    const list = element("ul");
    for (const p of group.players) list.append(element("li", p.display_name));
    box.append(card(group.name, list));
  }
  return box;
}
function dice(values: number[]) {
  const row = element("div", "", "dice");
  for (const value of values) {
    if (!Number.isInteger(value) || value < 1 || value > 6)
      throw Error("Invalid die");
    const img = document.createElement("img");
    img.src = "/shared/dice/" + value + ".svg";
    img.alt = format(ui.dieFace, { value });
    row.append(img);
  }
  return row;
}
function hand(cards: string[], play?: (index: number) => void) {
  const row = element("div", "", "hand");
  cards.forEach((name, i) => {
    if (
      !/^(back|(clubs|hearts|diamonds|spades)-(a|[2-9]|10|j|q|k))$/.test(name)
    )
      throw Error("Invalid card");
    const img = document.createElement("img");
    img.src = "/shared/cards/" + name + ".svg";
    img.alt = name === "back" ? ui.cardBack : name;
    if (play) {
      const b = button("", () => play(i));
      b.append(img);
      row.append(b);
    } else row.append(img);
  });
  return row;
}
function secretCard(value: string) {
  const box = element("div", "", "card secret");
  const text = element("p");
  const toggle = button(ui.revealSecret, () => {
    const reveal = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", String(reveal));
    toggle.textContent = reveal ? ui.hideSecret : ui.revealSecret;
    text.textContent = reveal ? value : "";
  });
  toggle.setAttribute("aria-expanded", "false");
  box.append(toggle, text);
  return box;
}
type Point = [number, number];
function drawingBoard(onStroke?: (stroke: Point[]) => void) {
  const node = document.createElement("canvas");
  node.width = 960;
  node.height = 540;
  node.setAttribute("aria-label", ui.canvas);
  const ctx = node.getContext("2d")!;
  ctx.lineWidth = 5;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.strokeStyle = "#211b36";
  function draw(stroke: Point[]) {
    if (!stroke.length) return;
    const [x, y] = stroke[0];
    ctx.beginPath();
    ctx.moveTo(x * node.width, y * node.height);
    for (const [a, b] of stroke) ctx.lineTo(a * node.width, b * node.height);
    ctx.stroke();
  }
  function point(e: PointerEvent): Point {
    const r = node.getBoundingClientRect();
    const clamp = (n: number) =>
      Math.round(Math.max(0, Math.min(1, n)) * 1000) / 1000;
    return [
      clamp((e.clientX - r.left) / r.width),
      clamp((e.clientY - r.top) / r.height),
    ];
  }
  let active: number | null = null,
    line: Point[] = [];
  if (onStroke) {
    node.style.touchAction = "none";
    node.onpointerdown = (e) => {
      if (active !== null || e.button !== 0) return;
      node.setPointerCapture(e.pointerId);
      active = e.pointerId;
      line = [point(e)];
      draw(line);
    };
    node.onpointermove = (e) => {
      if (e.pointerId !== active || line.length >= 2048) return;
      const next = point(e);
      draw([line[line.length - 1], next]);
      line.push(next);
    };
    node.onlostpointercapture = () => {
      if (active !== null) {
        active = null;
        onStroke(line);
        line = [];
      }
    };
  }
  return {
    node,
    set(strokes: Point[][]) {
      ctx.clearRect(0, 0, node.width, node.height);
      strokes.forEach(draw);
      draw(line);
    },
  };
}

export function components(signal: AbortSignal, spectator = false) {
  function timer() {
    const node = element("span", "", "timer");
    let deadline: number | null = null;
    const tick = () => {
      node.hidden = !deadline;
      node.textContent = deadline
        ? format(ui.seconds, {
            count: Math.max(0, Math.ceil(deadline - Date.now() / 1000)),
          })
        : "";
    };
    const interval = setInterval(tick, 250);
    signal.addEventListener("abort", () => clearInterval(interval), {
      once: true,
    });
    tick();
    return {
      node,
      set(value: number | null) {
        deadline = value;
        tick();
      },
    };
  }
  return Object.freeze({
    element,
    button,
    choices,
    scores,
    card,
    timer,
    vote,
    playerPicker,
    teams,
    dice,
    hand,
    secretCard: (value: string) =>
      spectator ? element("div") : secretCard(value),
    drawingBoard: (onStroke?: (stroke: Point[]) => void) =>
      drawingBoard(spectator ? undefined : onStroke),
  });
}
