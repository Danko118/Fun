export function mount(root, { ui, send, language }) {
  const labels =
    language === "ru"
      ? ["Синие", "Зелёные", "Передать"]
      : ["Blue", "Green", "Pass"];
  return {
    update({ state, participants, playerId, personal, online }) {
      const find = (id) => participants.find((p) => p.id === id);
      root.replaceChildren(
        ui.teams(
          state.teams.map((ids, i) => ({
            name: labels[i],
            players: ids.map(find).filter(Boolean),
          })),
        ),
        ui.element(
          "h3",
          state.runners.map((id) => find(id)?.display_name).join(" / "),
        ),
      );
      if (personal)
        root.append(
          ui.button(
            labels[2],
            () => send({ pass: true }),
            !online || !state.runners.includes(playerId),
          ),
        );
    },
  };
}
