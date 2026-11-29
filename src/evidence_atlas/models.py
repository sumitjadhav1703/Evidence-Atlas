"""Schema version 1 evidence records, shared by offline and future URL capture."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from .anchors import BLOCK_ID, SOURCE_ID

MAX_BYTES = 5 * 1024 * 1024
MAX_SOURCES = 40
SourceId = Annotated[str, StringConstraints(pattern=SOURCE_ID)]
BlockId = Annotated[str, StringConstraints(pattern=BLOCK_ID)]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
# RFC 3339 date-time with a time zone, as captured_at() writes it.
TIMESTAMP = (
    r"^[0-9]{4}-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])"
    r"T([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](\.[0-9]{1,6})?"
    r"(Z|[+-]([01][0-9]|2[0-3]):[0-5][0-9])$"
)


def _real_date(value: str) -> str:
    try:
        datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Not a valid date and time: {value}") from exc
    return value


Timestamp = Annotated[
    str, StringConstraints(pattern=TIMESTAMP), AfterValidator(_real_date)
]
Outcome = Literal[
    "ok",
    "blocked_robots",
    "blocked_policy",
    "teaser",
    "unsupported_type",
    "empty",
    "render_required",
    "deferred",
    "size_capped",
    "network_error",
]
BlockType = Literal["heading", "paragraph", "list_item", "table_cell", "code", "quote"]
InlineType = Literal[
    "strong", "emphasis", "code", "link", "subscript", "superscript", "strike"
]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Diagnostic(Record):
    code: str
    message: str
    count: int | None = Field(default=None, ge=0)


class TableSpan(Record):
    row: int = Field(ge=1)
    col: int = Field(ge=1)
    rowspan: int = Field(ge=1)
    colspan: int = Field(ge=1)
    header: bool


class InlineMark(Record):
    type: InlineType
    start: int = Field(ge=0)
    end: int = Field(ge=1)
    target: str | None = None


class CapturedLink(Record):
    target: str
    text: str
    in_main_content: bool


class Block(Record):
    id: BlockId
    type: BlockType
    level: int | None = Field(default=None, ge=1)
    text: str
    normalized_text_sha256: Digest
    parent: BlockId | None = None
    spans: TableSpan | None = None
    table_id: int | None = Field(default=None, ge=1)
    inline_marks: list[InlineMark] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_structure(self) -> "Block":
        if any(
            mark.start >= mark.end or mark.end > len(self.text)
            for mark in self.inline_marks
        ):
            raise ValueError("Inline mark offsets must fall inside block text")
        if (self.type == "table_cell") != (self.spans is not None) or (
            self.spans is None and self.table_id is not None
        ):
            raise ValueError("Only table cells have table spans")
        if self.type == "table_cell" and self.table_id is None:
            raise ValueError("Table cells need a table id")
        if self.type == "heading":
            if self.level is None or self.level > 6:
                raise ValueError("Headings need a level from 1 to 6")
        elif self.type != "list_item" and self.level is not None:
            # List items keep their nesting depth in level.
            raise ValueError("Only headings and list items have a level")
        return self


class Source(Record):
    id: SourceId
    title: str
    requested_url: str | None = None
    final_url: str | None = None
    fetched_at: Timestamp
    http_status: int | None = Field(default=None, ge=100, le=599)
    content_type: str | None = None
    charset: str | None = None
    parser_version: str
    sha256_raw: Digest | None = None
    outcome: Outcome
    bytes_kept: int = Field(default=0, ge=0, le=MAX_BYTES)
    diagnostics: list[Diagnostic] = Field(default_factory=list)
    excluded_blocks: int = Field(default=0, ge=0)
    injection_suspected: bool = False
    links: list[CapturedLink] = Field(default_factory=list)
    depth: int = Field(default=0, ge=0, le=2)
    reached_from: SourceId | None = None
    why: str = ""
    relevance_score: float = 0
    text_sha256: Digest
    blocks: list[Block] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_block_order(self) -> "Source":
        for index, block in enumerate(self.blocks, 1):
            if block.id != f"B{index}" or (
                block.parent is not None and int(block.parent[1:]) >= index
            ):
                raise ValueError(
                    "Blocks must be sequential and parents must precede children"
                )
        return self


class Limits(Record):
    depth: int = Field(default=0, ge=0, le=2)
    max_urls: int = Field(default=1, ge=1, le=MAX_SOURCES)
    max_bytes: int = Field(default=MAX_BYTES, ge=1, le=MAX_BYTES)
    caps_applied: list[str] = Field(default_factory=list)


class Evidence(Record):
    schema_version: Literal[1] = 1
    untrusted: Literal[True] = True
    topic: str = ""
    created_at: Timestamp
    limits: Limits = Field(default_factory=Limits)
    sources: list[Source] = Field(max_length=MAX_SOURCES)

    @model_validator(mode="after")
    def validate_sources(self) -> "Evidence":
        ids = {source.id for source in self.sources}
        if len(ids) != len(self.sources):
            raise ValueError("Source IDs must be unique")
        if len(ids) > self.limits.max_urls:
            raise ValueError("Evidence exceeds the recorded source limit")
        for source in self.sources:
            if source.reached_from is not None and (
                source.reached_from == source.id or source.reached_from not in ids
            ):
                raise ValueError(
                    f"{source.id} is reached from {source.reached_from}, "
                    "which is not another source in this pack"
                )
        return self
