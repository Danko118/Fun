import secrets


class Game:
    def start(self, context):
        self.values = []
        self.last = None

    def handle_action(self, player_id, payload, context):
        if payload.get("action") != "roll":
            raise ValueError("Unknown action")
        self.values = [1 + secrets.randbelow(6) for _ in range(2)]
        self.last = context.players[player_id].display_name

    def public_state(self, context):
        return {"values": self.values, "last": self.last}

    def private_state(self, player_id, context):
        return {}

    def stop(self, context):
        pass
