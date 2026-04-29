"""Schemas Pydantic para Social Service API."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class InviteCodeOut(BaseModel):
    code: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ScanIn(BaseModel):
    code: str


class FriendProfileOut(BaseModel):
    user_id: UUID
    full_name: str | None
    avatar_id: str | None
    total_cards: int
    total_decks: int
    primary_game: str | None

    model_config = {"from_attributes": True}


class ScanOut(BaseModel):
    profile: FriendProfileOut | None
    request_sent: bool
    message: str


class FriendshipOut(BaseModel):
    user_id_1: UUID
    user_id_2: UUID
    status: str
    action_user_id: UUID
    created_at: datetime

    model_config = {"from_attributes": True}


class AreFriendsOut(BaseModel):
    are_friends: bool
    user_a: UUID
    user_b: UUID
