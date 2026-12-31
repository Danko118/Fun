export function mount(root, { ui, send, display, spectator, translate = (_, fallback, params) => fallback.replace(/\{(\w+)\}/g, (_, key) => params[key]) }) {
  const count = ui.element("strong");
  const tap = ui.button(translate("tap", "Нажать"), () => send({ action: "click" }));
  tap.className = "tap";
  const row = ui.element("div");
  if (display || spectator) root.append(row);
  else root.append(ui.element("h3", translate("clicks", "Ваши нажатия")), count, tap, row);
  return {
    update({ state, personal, online, players }) {
      count.textContent = personal?.your_clicks ?? "—";
      tap.disabled = !personal || !online;
      row.replaceChildren(ui.scores(players, state.clicks));
    },
  };
}
