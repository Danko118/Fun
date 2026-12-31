import secrets


class Game:
    def start(self, context):
        self.spy = secrets.choice(list(context.players))
        self.votes = {}
        self.done = False
        context.set_timer(120)

    def handle_action(self, player_id, payload, context):
        target = payload.get("target")
        if not isinstance(target, str) or target not in context.players or player_id in self.votes:
            raise ValueError("Invalid target")
        self.votes[player_id] = target

    def public_state(self, context):
        return {"count": len(self.votes)}

    def private_state(self, player_id, context):
        return {"role": "spy" if player_id == self.spy else "agent", "voted": player_id in self.votes}

    def on_player_event(self, player_id, event, context):
        if event in ("left", "kicked"):
            self.votes = {k: v for k, v in self.votes.items() if player_id not in (k, v)}
            if player_id == self.spy:
                self.done = True

    def on_timeout(self, context):
        self.done = True

    def get_results(self, context):
        if not self.done and len(self.votes) < len(context.players):
            return None
        found = list(self.votes.values()).count(self.spy) > len(context.players) // 2
        winners = [p for p in context.players if (p != self.spy) == found] if self.spy in context.players else []
        return {"points": {p: int(p in winners) for p in context.players}, "winners": winners}

    def stop(self, context):
        pass
