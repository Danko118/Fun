class Game:
    def start(self, context):
        self.groups = [list(context.players)[i::2] for i in range(2)]
        self.passed = set()
        self.expired = False
        context.set_timer(90)

    def active(self, context):
        return [[pid for pid in group if pid in context.players] for group in self.groups]

    def runners(self, context):
        return [next((p for p in team if p not in self.passed), None) for team in self.active(context)]

    def handle_action(self, player_id, payload, context):
        if payload.get("pass") is not True or player_id not in self.runners(context):
            raise ValueError("Wait for your turn")
        self.passed.add(player_id)

    def public_state(self, context):
        return {"teams": self.active(context), "runners": self.runners(context)}

    def private_state(self, player_id, context):
        return {}

    def on_timeout(self, context):
        self.expired = True

    def get_results(self, context):
        teams = self.active(context)
        if not self.expired and all(teams) and None not in self.runners(context):
            return None
        winners = next((team for team in teams if team and set(team) <= self.passed), [])
        return {"points": {p: int(p in winners) for p in context.players}, "winners": winners}

    def stop(self, context):
        pass
