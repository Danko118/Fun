export function mount(root, { ui, send, translate = (_, fallback, params) => fallback.replace(/\{(\w+)\}/g, (_, key) => params[key]) }) {
  const header = ui.element("header");
  const round = ui.element("h3");
  const timer = ui.timer();
  header.append(round, timer.node);
  const question = ui.element("h2");
  const options = ui.element("div");
  const note = ui.element("p", translate("accepted", "Ответ принят. Ждём других игроков…"), "waiting");
  const row = ui.element("div");
  root.append(header, question, options, note, row);
  let last;
  return {
    update({ state, personal, online, players, match }) {
      round.textContent =
        translate("round", "Вопрос {round} из {total}", {round:state.round ?? state.total,total:state.total});
      timer.set(match.deadline);
      question.textContent = state.text || translate("summary", "Подводим итоги…");
      const disabled = !personal || !online || personal.choice != null;
      const key = JSON.stringify([
        state.round,
        state.choices,
        personal?.choice,
        disabled,
      ]);
      if (last !== key) {
        last = key;
        options.replaceChildren(
          ui.choices(
            state.choices || [],
            (choice) => send({ action: "answer", choice, round: state.round }, {phaseId:state.phase_id}),
            personal?.choice,
            disabled,
          ),
        );
      }
      note.hidden = personal?.choice == null;
      row.replaceChildren(ui.scores(players, state.correct));
    },
  };
}
