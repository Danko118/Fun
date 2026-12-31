class Game:
    def __init__(self):
        self.clicks = {}

    def start(self, context):
        self.clicks = {player_id: 0 for player_id in context.players}

    def handle_action(self, player_id, payload, context):
        if payload.get("action") != "click":
            raise ValueError("Unknown action")
        self.clicks[player_id] = self.clicks.get(player_id, 0) + 1
        context.add_score(player_id, 1)

    def public_state(self, context):
        return {
            "clicks": {pid: self.clicks[pid] for pid in context.players},
            "players": [p.public_dict() for p in context.players.values()],
        }

    def private_state(self, player_id, context):
        return {"your_clicks": self.clicks.get(player_id, 0)}

    def stop(self, context):
        pass
