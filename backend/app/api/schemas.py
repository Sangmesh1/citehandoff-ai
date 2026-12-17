import re
import unicodedata
from typing import Annotated, Literal, Self

from email_validator import EmailNotValidError, validate_email
from fastapi import UploadFile
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_validator,
)

from ..contacts import PHONE_SEPARATOR
from ..pricing import PRICES, Currency, Plan, Region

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


class Signup(Input):
    username: Annotated[Username, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,63}$")]
    email: Annotated[Text, Field(max_length=254)]
    password: str = Field(min_length=12, max_length=1024)
    region: Region = "IN"
    plan: Plan = "free"

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        try:
            return validate_email(
                value, check_deliverability=False, allow_smtputf8=False
            ).ascii_email.lower()
        except EmailNotValidError as exc:
            raise ValueError("Use a valid email address.") from exc

    @field_validator("password")
    @classmethod
    def valid_password(cls, value: str) -> str:
        if len(value.strip()) < 12 or any(ord(char) < 32 for char in value):
            raise ValueError("Use at least 12 characters.")
        return value


class Session(BaseModel):
    display_name: str | None = None
    token: str
    role: Role
    expires_at: str
    staff_id: str


class BusinessSession(Session):
    workspace_id: str
    username: str
    region: Region
    plan: Plan


class DeletionReceipt(BaseModel):
    request_id: str
    requested_at: str
    status: Literal["pending"] = "pending"


class Profile(BaseModel):
    staff_id: str
    username: str
    display_name: str
    email: str | None
    role: Role
    workspace_id: str
    region: Region
    currency: Currency
    plan: Plan
    deletion_request: DeletionReceipt | None


class ProfileUpdate(Input):
    display_name: str | None = Field(default=None, max_length=100)
    region: Region | None = None
    currency: Currency | None = None
    plan: Plan | None = None

    @field_validator("display_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if (
            not value
            or not value.strip()
            or any(unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"} for c in value)
        ):
            raise ValueError("Enter a visible name on one line.")
        return value.strip()

    @model_validator(mode="after")
    def validate_patch(self) -> Self:
        if not self.model_fields_set or any(
            getattr(self, k) is None for k in self.model_fields_set
        ):
            raise ValueError("Provide one or more non-null values.")
        if self.region and self.currency and PRICES[self.region][0] != self.currency:
            raise ValueError("Region and currency must match.")
        return self


class DeleteRequest(Input):
    password: str = Field(min_length=1, max_length=1024)
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Confirmation is required.")
        return value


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
    proposed_tool: Literal["prepare_lead"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )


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


class LeadFields(Input):
    contact_method: Literal["email", "phone"]
    contact_value: Annotated[Text, Field(max_length=254)]
    request: Annotated[Text, Field(max_length=2000)]

    @field_validator("contact_value")
    @classmethod
    def normalize_contact(cls, value: str, info: ValidationInfo) -> str:
        if info.data.get("contact_method") == "email":
            try:
                return validate_email(
                    value, check_deliverability=False, allow_smtputf8=False
                ).normalized
            except EmailNotValidError:
                raise ValueError("Invalid email") from None
        value = re.sub(PHONE_SEPARATOR, " ", value)
        if not re.fullmatch(r"\+?(?:[0-9]|\([0-9]{1,6}\)|[ .])+", value):
            raise ValueError("Invalid phone")
        number = re.sub(r"[ ().]", "", value)
        if not re.fullmatch(r"(?:\+[1-9]|[0-9])[0-9]{6,14}", number):
            raise ValueError("Invalid phone")
        return number

    @field_validator("request")
    @classmethod
    def check_text(cls, value: str) -> str:
        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", value):
            raise ValueError("Invalid request text")
        return value.replace("\r\n", "\n").replace("\r", "\n")


class LeadInput(LeadFields):
    conversation_id: Annotated[Text, Field(max_length=100)]


class LeadPreview(LeadFields):
    preview_token: str


class LeadConfirmation(LeadInput):
    preview_token: str = Field(min_length=1, max_length=256)
    confirmed: StrictBool


class LeadReceipt(BaseModel):
    lead_id: str
    status: Literal["saved"] = "saved"


class LeadFilters(Input):
    cursor: Annotated[Text, Field(max_length=100)] | None = None
    limit: int = Field(default=25, ge=1, le=100)
    off_hours: Literal["true", "false"] | None = None


class InboxLead(LeadFields):
    lead_id: str
    off_hours: bool
    created_at: str


class LeadList(BaseModel):
    items: list[InboxLead]
    next_cursor: str | None
