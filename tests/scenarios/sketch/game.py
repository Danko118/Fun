class Game:
    def start(self, context):
        self.strokes = []
        self.points = 0

    def handle_action(self, player_id, payload, context):
        stroke = payload.get("stroke")
        if player_id != next(iter(context.players)) or not isinstance(stroke, list):
            raise ValueError("Not a stroke from the artist")
        if not 1 <= len(stroke) <= 2048 or self.points + len(stroke) > 8192 or len(self.strokes) >= 128:
            raise ValueError("Canvas full")
        for pair in stroke:
            if not isinstance(pair, list) or len(pair) != 2 or not all(
                type(x) in (float, int) and 0 <= x <= 1 for x in pair
            ):
                raise ValueError("Invalid point")
        self.strokes.append(stroke)
        self.points += len(stroke)

    def public_state(self, context):
        return {"strokes": self.strokes, "artist": next(iter(context.players))}

    def private_state(self, player_id, context):
        return {"draw": player_id == next(iter(context.players))}

    def stop(self, context):
        pass
