export function mount(root, { ui, send, language }) {
  const labels = language === "ru" ? ["Парк", "Кино"] : ["Park", "Cinema"];
  return {
    update({ state, personal, online }) {
      root.replaceChildren(ui.element("h2", state.count + " / " + state.total));
      if (state.tally)
        root.append(
          ui.element(
            "h3",
            labels.map((v, i) => v + " · " + state.tally[i]).join(" / "),
          ),
        );
      else if (personal)
        root.append(
          ui.vote(labels, (vote) => send({ vote }), personal.my_vote, !online),
        );
    },
  };
}
