export function mount(root, { ui, send, language }) {
  const finish = language === "ru" ? "Подвести итоги" : "Score";
  return {
    update({ state, personal, participants, online }) {
      const options = { phaseId: state.phase_id };
      root.replaceChildren(
        ui.element("h3", state.ready + " / " + participants.length),
      );
      if (state.cards.length) {
        root.append(ui.hand(state.cards));
        if (personal)
          root.append(
            ui.button(finish, () => send({ finish: true }, options), !online),
          );
      } else if (personal && !personal.played && online)
        root.append(ui.hand(personal.hand, (card) => send({ card }, options)));
      else root.append(ui.hand(participants.map(() => "back")));
    },
  };
}
