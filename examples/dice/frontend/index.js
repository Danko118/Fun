export function mount(root, { ui, send, translate }) {
  const result = ui.element("div");
  const button = ui.button(translate("roll", "Roll dice"), () =>
    send({ action: "roll" }),
  );
  root.append(result, button);
  return {
    update({ state, personal, online }) {
      button.hidden = !personal;
      button.disabled = !online || !personal;
      result.replaceChildren(ui.dice(state.values));
      if (state.last)
        result.append(
          ui.element(
            "h2",
            state.last + " · " + state.values.reduce((a, b) => a + b, 0),
          ),
        );
    },
  };
}
