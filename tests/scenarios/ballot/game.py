class Game:
    def start(self, context):
        self.votes = {}

    def handle_action(self, player_id, payload, context):
        choice = payload.get("vote")
        if player_id in self.votes or type(choice) is not int or choice not in (0, 1):
            raise ValueError("Invalid ballot")
        self.votes[player_id] = choice

    def public_state(self, context):
        votes = [self.votes[p] for p in context.players if p in self.votes]
        return {"count": len(votes), "total": len(context.players),
                "tally": [votes.count(0), votes.count(1)] if len(votes) == len(context.players) else None}

    def private_state(self, player_id, context):
        return {"my_vote": self.votes.get(player_id)}

    def stop(self, context):
        self.votes.clear()
