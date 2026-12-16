from typing import Annotated, Literal

from fastapi import UploadFile
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
)

Role = Literal["admin", "operator"]
State = Literal["draft", "published", "retired"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Username = Annotated[Text, Field(max_length=100)]
Title = Annotated[Text, Field(max_length=250)]


class APIError(Exception):
    def __init__(self, status: int, code: str, message: str, field: str | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.field = status, code, message, field


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    username: Username
    password: str = Field(min_length=1, max_length=1024)


class Session(BaseModel):
    token: str
    role: Role
    expires_at: str
    staff_id: str


class Metadata(Input):
    title: Title
    source_id: Annotated[Text, Field(max_length=100)] | None = None
    expires_at: AwareDatetime | None = None

    @field_validator("expires_at", mode="before")
    @classmethod
    def require_timestamp(cls, value):
        if value is not None and (not isinstance(value, str) or "T" not in value):
            raise ValueError("Use an ISO timestamp with timezone")
        return value


class Upload(Metadata):
    file: UploadFile


class FAQ(Metadata):
    question: Text
    answer: Text


class Publish(Input):
    approved: StrictBool
    expected_revision: int = Field(strict=True, ge=1)


class Published(BaseModel):
    version_id: str
    state: Literal["published"] = "published"
    indexed: int


class Retired(BaseModel):
    version_id: str
    state: Literal["retired"] = "retired"


class Filters(Input):
    cursor: Annotated[Text, Field(max_length=100)] | None = None
    limit: int = Field(default=25, ge=1, le=100)
    state: State | None = None


class Version(BaseModel):
    source_id: str
    version_id: str
    revision: int
    state: State


class SourceItem(Version):
    title: str
    expires_at: str | None


class SourceList(BaseModel):
    items: list[SourceItem]
    next_cursor: str | None


class Passage(BaseModel):
    id: int
    section: str
    body: str


class Preview(BaseModel):
    version_id: str
    state: State
    passages: list[Passage]


class Conversation(BaseModel):
    conversation_id: str
    token: str
    expires_at: str


class ChatInput(Input):
    conversation_id: Annotated[Text, Field(max_length=100)]
    request_id: Annotated[Text, Field(max_length=100)]
    message: str = Field(min_length=1, max_length=2000)

    @field_validator("message")
    @classmethod
    def nonblank(cls, message: str) -> str:
        if not message.strip():
            raise ValueError("Message cannot be empty")
        return message


class Citation(BaseModel):
    claim_no: int
    passage_id: int
    version_id: str
    section: str
    quote: str


class ChatReply(BaseModel):
    turn_id: str
    outcome: Literal["answer", "clarify", "handoff"]
    reply: str
    citations: list[Citation]
    handoff_id: str | None


class Evidence(BaseModel):
    passage_id: int
    section: str
    body: str


class CitedPassage(Evidence):
    version_id: str
    title: str


Status = Literal["open", "in_progress", "resolved"]


class QueueFilters(Input):
    cursor: Annotated[Text, Field(max_length=100)] | None = None
    limit: int = Field(default=25, ge=1, le=100)
    status: Status | None = None


class HandoffUpdate(Input):
    expected_status: Status
    status: Status
    resolution: Annotated[Text, Field(max_length=4000)] | None = None


class Case(BaseModel):
    id: str
    status: Status
    assignee_id: str | None


class CaseItem(Case):
    turn_id: str
    reason: str


class CaseList(BaseModel):
    items: list[CaseItem]
    next_cursor: str | None


class CaseState(Case):
    resolution: str | None


class Exchange(BaseModel):
    question: str
    reply: str


class CaseDetail(CaseState):
    reason: str
    history: list[Exchange]
    hits: list[Evidence]
