from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class NamedRequest(BaseModel):
    avatar_id: str | None = Field(default=None, min_length=1, max_length=128)
    model_config = ConfigDict(extra="forbid")

    @field_validator("display_name", "host_name", mode="before", check_fields=False)
    @classmethod
    def trim_name(cls, value):
        return value.strip() if isinstance(value, str) else value


class CreateSessionRequest(NamedRequest):
    host_name: str = Field(default="Host", min_length=1, max_length=24)


class JoinSessionRequest(NamedRequest):
    display_name: str = Field(min_length=1, max_length=24)
    player_id: str | None = None
    rejoin_token: str | None = None

    @model_validator(mode="after")
    def check_pair(self):
        if (self.player_id is None) != (self.rejoin_token is None):
            raise ValueError("Both player_id and rejoin_token are required")
        return self


class RejoinRequest(NamedRequest):
    player_id: str = Field(min_length=1)
    rejoin_token: str = Field(min_length=1)
    display_name: str | None = Field(default=None, min_length=1, max_length=24)


class ActionMessage(BaseModel):
    action_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9._:-]{1,80}$")
    phase_id: str | None = Field(default=None, min_length=1, max_length=80)
    match_id: str | None = None
    type: str
    payload: dict[str, Any] = Field(default_factory=dict)


class GameManifest(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True, str_strip_whitespace=True)
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    api_version: int = Field(default=0, ge=0, le=1)
    kind: Literal["game", "tool"] = "game"
    phase_guard: bool = False
    frontend_api_version: int | None = Field(default=None, ge=1, le=1)
    description: str = ""
    category: str = Field(default="other", min_length=1, max_length=50)
    author: str | None = Field(default=None, min_length=1, max_length=128)
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    environment_format: int | None = Field(default=None, ge=1)
    default_environment: str | None = Field(default=None, min_length=1)
    min_players: int = Field(ge=1)
    max_players: int = Field(ge=1)

    @model_validator(mode="after")
    def check_range(self):
        if self.kind == "tool" and self.api_version != 1:
            raise ValueError("Tools require Game API 1")
        if self.max_players < self.min_players:
            raise ValueError("Invalid player range")
        return self


class StartGameRequest(BaseModel):
    player_ids: list[str] | None = Field(default=None, min_length=1, max_length=256)

    @field_validator("player_ids")
    @classmethod
    def unique_players(cls, ids):
        if ids is not None and len(set(ids)) != len(ids):
            raise ValueError("Duplicate participant")
        return ids

    model_config = ConfigDict(extra="forbid")
    environment_id: str | None = Field(default=None, min_length=1)
    settings: dict[str, Any] = Field(default_factory=dict)


class RoomOptions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    name: str = Field(default="", max_length=40)
    capacity: int = Field(default=256, ge=1, le=256)
    locked: bool = False
    approval: bool = False
