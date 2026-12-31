export function mount(root, { ui, send, language }) {
  const roles =
    language === "ru"
      ? { spy: "Шпион", agent: "Агент" }
      : { spy: "Spy", agent: "Agent" };
  return {
    update({ personal, state, participants, online }) {
      root.replaceChildren(
        ui.element("h2", state.count + " / " + participants.length),
      );
      if (!personal) return;
      root.append(ui.secretCard(roles[personal.role]));
      if (online && !personal.voted)
        root.append(
          ui.playerPicker(participants, (target) => send({ target })),
        );
    },
  };
}
