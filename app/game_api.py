"""Public plugin contracts for Game API 1."""
from pydantic import BaseModel, ConfigDict, Field


class GameData(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False,
                              str_strip_whitespace=True, validate_default=True)


class EnvironmentManifest(GameData):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    game_id: str = Field(min_length=1)
    format_version: int = Field(ge=1)
    version: str = Field(min_length=1)


class GameResult(GameData):
    points: dict[str, int]
    winners: list[str] = Field(default_factory=list)
    stats: dict[str, int] = Field(default_factory=dict)
