export function mount(root, { ui, send }) {
  let board, editable;
  const count = ui.element("output");
  return {
    update({ state, personal, playerId, online }) {
      const draw = !!personal?.draw && online && playerId === state.artist;
      if (editable !== draw) {
        editable = draw;
        board = ui.drawingBoard(
          draw ? (stroke) => send({ stroke }) : undefined,
        );
        root.replaceChildren(board.node, count);
      }
      board.set(state.strokes);
      count.textContent = String(state.strokes.length);
    },
  };
}
