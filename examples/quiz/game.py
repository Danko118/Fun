from pydantic import Field, model_validator

from app.game_api import GameData, GameResult


class Question(GameData):
    text: str = Field(min_length=1)
    choices: list[str] = Field(min_length=2, max_length=6)
    answer: int = Field(ge=0)

    @model_validator(mode="after")
    def check_answer(self):
        if self.answer >= len(self.choices) or not all(self.choices) or len(set(self.choices)) != len(self.choices):
            raise ValueError("Invalid answer or choices")
        return self


class Game:
    class Settings(GameData):
        seconds: int = Field(default=20, ge=1, le=120, title="Время на вопрос, сек.")
        winner_points: int = Field(default=3, ge=1, le=10, title="Очки за победу")

    class Environment(GameData):
        questions: list[Question] = Field(min_length=1, max_length=100)

    def start(self, context):
        self.index = 0
        self.answers = {}
        self.correct = dict.fromkeys(context.players, 0)
        context.set_timer(context.settings.seconds)

    def handle_action(self, player_id, payload, context):
        question = context.environment.questions[self.index]
        choice = payload.get("choice")
        if (payload.get("action") != "answer" or type(payload.get("round")) is not int
                or payload["round"] != self.index + 1 or player_id in self.answers
                or type(choice) is not int or not 0 <= choice < len(question.choices)):
            raise ValueError("Invalid answer")
        self.answers[player_id] = choice
        if self.answers.keys() >= context.players.keys():
            self.advance(context)

    def on_player_event(self, player_id, event, context):
        if event in ("left", "kicked"):
            self.answers.pop(player_id, None)
            if context.players and self.answers.keys() >= context.players.keys():
                self.advance(context)

    def on_timeout(self, context):
        self.advance(context)

    def advance(self, context):
        questions = context.environment.questions
        for pid in context.players:
            if self.answers.get(pid) == questions[self.index].answer:
                self.correct[pid] += 1
        self.answers.clear()
        self.index += 1
        if self.index < len(questions):
            context.set_timer(context.settings.seconds)

    def public_state(self, context):
        questions = context.environment.questions
        state = {"phase_id": f"question-{self.index + 1}", "total": len(questions), "correct": {p: self.correct[p] for p in context.players}}
        if self.index < len(questions):
            question = questions[self.index]
            state.update(round=self.index + 1, text=question.text, choices=question.choices)
        return state

    def private_state(self, player_id, context):
        return {"choice": self.answers.get(player_id)}

    def get_results(self, context):
        if self.index < len(context.environment.questions):
            return None
        best = max(self.correct[p] for p in context.players)
        winners = [p for p in context.players if best and self.correct[p] == best]
        return GameResult(
            winners=winners,
            points={p: context.settings.winner_points if p in winners else 0 for p in context.players},
            stats={"rounds": self.index},
        )

    def stop(self, context):
        pass

