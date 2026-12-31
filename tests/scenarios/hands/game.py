import secrets


class Game:
    def start(self, context):
        deck = [f"{s}-{r}" for s in ("hearts", "clubs", "spades", "diamonds") for r in range(2, 11)]
        secrets.SystemRandom().shuffle(deck)
        self.hands = {pid: [deck.pop(), deck.pop()] for pid in context.players}
        self.played = {}
        self.done = False
        context.set_timer(90)

    def revealed(self, context):
        return self.played.keys() >= context.players.keys()

    def handle_action(self, player_id, payload, context):
        if self.revealed(context) and payload.get("finish") is True:
            self.done = True
            return
        index = payload.get("card")
        if player_id in self.played or type(index) is not int or index not in (0, 1):
            raise ValueError("Invalid card")
        self.played[player_id] = self.hands[player_id][index]

    def public_state(self, context):
        reveal = self.revealed(context)
        return {"phase_id": "reveal" if reveal else "choose",
                "ready": len(set(self.played) & context.players.keys()),
                "cards": [self.played[p] for p in context.players] if reveal else []}

    def private_state(self, player_id, context):
        return {"hand": self.hands[player_id], "played": player_id in self.played}

    def on_timeout(self, context):
        self.done = True

    def get_results(self, context):
        if not self.done:
            return None
        values = {p: int(self.played[p].split("-")[1]) if p in self.played else 0 for p in context.players}
        best = max(values.values())
        winners = [p for p in values if best and values[p] == best]
        return {"points": {p: int(p in winners) for p in values}, "winners": winners}

    def stop(self, context):
        pass
