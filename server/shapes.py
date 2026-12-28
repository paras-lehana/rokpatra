"""What goes in and what comes out of the API. FastAPI checks requests with these and writes openapi.json from them."""
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field

from rokpatra.bulk import MAX_LINES, MAX_TEXT, day_problem, is_day
from rokpatra.lookup import _FORMS
from rokpatra.reviews import CHOICES

# One code needs a word: it speaks of the order, not of the medicine.
LIFTED = "allowed_again: the order was withdrawn, or a court set it aside. That does not clear the medicine."
Status = Annotated[Literal["prohibited", "suspended", "restricted", "allowed_again", "stayed", "unknown"], Field(description=LIFTED)]
Answer = Literal["prohibited", "suspended", "restricted", "depends", "similar", "person", "allowed_again", "stayed", "unknown", "not_found", "unread", "bad_date"]
Action = Literal["prohibit", "suspend", "restrict"]
Question = Literal["name", "date", "strength", "form", "age", "species"]
FORMS = tuple(name for name, _ in _FORMS)


def _real_day(text):
    if not is_day(text):
        raise ValueError("a day is written like 2026-01-31")
    return text


def _come_day(text):
    if problem := day_problem(text):
        raise ValueError(problem.rstrip("."))
    return text


def _number(value):
    if isinstance(value, bool):                 # Python would take true for an age of 1 year
        raise ValueError("this has to be a number")
    return value


def _known_form(text):
    if text not in FORMS:                       # lookup.py takes an unknown form for "another form than the order names", which would be wrong
        raise ValueError("use one of: " + ", ".join(FORMS))
    return text


Day = Annotated[str, AfterValidator(_real_day), Field(json_schema_extra={"format": "date"})]
AnswerDay = Annotated[str, AfterValidator(_come_day), Field(json_schema_extra={"format": "date"})]
Form = Annotated[str, BeforeValidator(lambda v: v.strip().lower() if isinstance(v, str) else v), AfterValidator(_known_form), Field(json_schema_extra={"enum": list(FORMS)})]


class Strict(BaseModel):
    """A name we do not know in a request is refused. A misspelt `strenght` would otherwise change the answer without a word."""
    model_config = ConfigDict(extra="forbid")


# ---- questions ---------------------------------------------------------------------------------------------------------------
class Medicine(Strict):
    text: str = Field(min_length=1, max_length=MAX_TEXT, description="Every ingredient as printed on the pack, or an order number.")
    strength: str | None = Field(None, max_length=60, description="Strength, when the text has one ingredient and does not give it.")
    form: Form | None = Field(None, description="Form of the medicine.")
    release: Literal["immediate", "modified"] | None = Field(None, description="modified for SR, ER, XR or CR tablets.")
    coat: Literal["enteric", "none"] | None = Field(None, description="Does the pack say that a part of the product is enteric coated?")
    age: Annotated[float | None, BeforeValidator(_number)] = Field(None, ge=0, le=130, allow_inf_nan=False, description="Age of the patient in years.")
    species: Literal["human", "animal"] | None = Field(None, description="Who takes it.")
    animal: Literal["food", "other"] | None = Field(None, description="For an animal: food for one that gives food, such as milk, eggs or meat (cattle, goats, poultry, fish), other for one that does not (a dog, a cat).")


class CheckQuestion(Medicine):
    on: AnswerDay | None = Field(None, description="Answer as of this day. Leave it out for today.")


class Line(Medicine):
    on: str | None = Field(None, max_length=40, description="The day of this line, for example the date of the bill. A day we cannot read is reported for that line only.")


class BulkQuestion(Strict):
    lines: list[Line | Annotated[str, Field(min_length=1, max_length=MAX_TEXT)]] = Field(
        min_length=1, max_length=MAX_LINES, description=f"Up to {MAX_LINES:,} lines, each a text or an object.")
    on: AnswerDay | None = Field(None, description="The day for lines without their own.")
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"lines": [
        "nimesulide 200 mg tablet", {"text": "glimepiride 2 mg + pioglitazone 15 mg + metformin 850 mg", "on": "2020-01-31"}, "paracetamol 500 mg"]}]})


class OrderFilter(Strict):
    q: str | None = Field(None, min_length=1, max_length=200, description="Words, ingredients or an order number.")
    year: int | None = Field(None, ge=1900, le=2100, description="Year of the order.")
    action: Action | None = Field(None, description="What the order did.")
    status: Status | None = Field(None, description=f"Status, today or on the day given with on. {LIFTED}")
    species: Literal["human", "animal"] | None = Field(None, description="Orders about people or about animals. Orders about both are always shown.")
    on: AnswerDay | None = Field(None, description="Show the status of this day. Orders made later are left out.")
    page: int = Field(1, ge=1, le=10_000, description="Page of the list.")
    per_page: int = Field(50, ge=1, le=500, description="Orders on one page.")


class ChangeFilter(Strict):
    since: Day | None = Field(None, description="Only changes of this day or later.")
    page: int = Field(1, ge=1, le=10_000, description="Page of the list.")
    per_page: int = Field(50, ge=1, le=500, description="Changes on one page.")


class AskQuestion(Strict):
    q: str = Field(min_length=1, max_length=MAX_TEXT, description="A question in English or Hindi.")
    on: AnswerDay | None = Field(None, description="Answer as of this day. Leave it out for today.")
    lang: Literal["en", "hi"] | None = Field(None, description="Language of the answer. Without it, the language of the question.")


class MessageIn(Strict):
    text: str = Field(min_length=1, max_length=1000, description="The message as it was sent.")
    lang: Literal["en", "hi"] | None = Field(None, description="Language of the answer. Without it, the language of the message.")
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"text": "nimesulide 200 mg tablet"}]})


class ReadIn(Strict):
    pages: list[str] = Field(min_length=1, max_length=6, description="1 to 6 page pictures, PNG or JPEG, as base64. Together at most 12 MB.")
    kind: Literal["notice", "pack"] = Field(description="What the pictures show.")


class ReviewIn(BaseModel):
    choice: str = Field(json_schema_extra={"enum": list(CHOICES)}, description="Which reading is right.")
    value: str | None = Field(None, description="What the page says, when the choice is other. null when the page does not give it.")
    reviewer: str = Field(description="Name or initials of the person.")
    role: str = Field(description="Role of the person.")


# ---- answers -----------------------------------------------------------------------------------------------------------------
class Problem(BaseModel):
    error: str = Field(description="What went wrong, in one sentence.")


class Health(BaseModel):
    ok: bool
    version: str
    reader: Literal["cache", "patram"] = Field(description="cache replays saved Patram answers. patram reads new pages.")
    asr: Literal["none", "shrutam"] = Field(description="Whether speech is switched on.")
    covers_until: str | None = Field(description="The day up to which orders were read.")
    built_on: str | None
    entries: int | None = Field(description="Entries in the registry.")
    orders_read: int | None = Field(description="Orders that were read.")


class Strength(BaseModel):
    op: Literal["=", ">", "<"] = Field(description="> means above, < means below.")
    value: int | float
    unit: str


class Ingredient(BaseModel):
    name: str
    strength: Strength | list[Strength] | None = Field(description="A list when the order prints several strengths.")


class Basis(BaseModel):
    """The step that set the status."""
    what: str = Field(description="What happened, in one line.")
    date: str
    title: str
    url: str = Field(description="The official file.")
    page: int | None = Field(description="Page in that file.")
    waiting: bool = Field(description="true when this line was read once and waits for a check.")


class Step(BaseModel):
    """One line of what happened to an order."""
    no: str | None = Field(description="Number of the order or of the court case.")
    date: str
    what: str


class Match(BaseModel):
    id: str = Field(description="Number and date of the order. Numbers repeat, so both belong together.")
    text: str = Field(description="The drug as the order prints it.")
    action: str
    applies: Literal["yes", "no", "depends", "class"] = Field(description="class: a pharmacist has to decide whether the order covers this product, see decide.")
    ask: list[Question]
    why_not: list[Question] = Field(description="For no: what the order names differently. That is no statement about the product.")
    decide: Literal["group", "use", "form", "kind"] | None = Field(description="What a pharmacist has to decide: does the product belong to a group of drugs, is it for the use, form or kind of test that the order names?")
    misses: list[Question] = Field(description="For a restriction: what lies outside the conditions that the order prints.")
    status: Status | None
    since: str | None
    strengths: list[Strength | list[Strength] | None]
    form: str | None
    age_below: int | None = Field(description="The order is about patients younger than this. For a restriction it is the age in the warning that the label must carry: the order itself covers every pack.")
    species: str
    animals: Literal["food"] | None = Field(description="food: the order names food producing animals only.")
    condition_text: str | None
    import_only: bool = Field(description="true when the order stops the import and nothing else.")
    open_questions: list[str] = Field(description="What is not settled about this order.")
    left_out: bool = Field(description="true when the order stops the group of medicines, but its words leave this product out.")
    sale_from: str | None = Field(description="On the day asked for only making was stopped. Sale and distribution stopped on this day.")
    via: Step | None = Field(description="For a question about an order number: the step that carries this number, when the order it belongs to has another one.")
    later: list[Step] = Field(description="What happened after that step, oldest first.")
    source: Basis | None


class Difference(BaseModel):
    kind: Literal["swapped", "added", "missing"]
    yours: str | None
    order: str | None


class Similar(BaseModel):
    id: str
    text: str
    status: Status
    since: str | None
    difference: Difference
    source: Basis | None


class CameLater(BaseModel):
    no: str
    date: str = Field(description="The date of the order.")
    starts: str | None = Field(None, description="The day from which the order is in force, when that is later than its date.")


class CheckAnswer(BaseModel):
    result: Literal["MATCH", "CONDITIONAL", "SIMILAR", "NOT_FOUND", "NEED_MORE"] = Field(description="NOT_FOUND does not clear a medicine.")
    status: Status | None = Field(description=f"Status of the first match on the day asked for. {LIFTED}")
    since: str | None
    message: str = Field(description="The answer in one or two sentences.")
    ask: list[Question] = Field(description="What we need to know to decide.")
    questions: list[str] = Field(description="The same as questions to a person.")
    matches: list[Match]
    similar: list[Similar] = Field(description="Orders in force for a product that differs by one ingredient.")
    unknown_names: list[str]
    suggestions: dict[str, list[str]] = Field(description="Close names for each name we do not know. A person has to choose.")
    ingredients: list[Ingredient] = Field(description="What we understood.")
    mentions: int = Field(description="Stopped combinations that contain this name.")
    came_later: CameLater | None = Field(description="For a past day on which no order in force was found for this product: an order that came, or started, after that day and may cover it.")
    covers_until: str
    orders_read: int


class LineOrder(BaseModel):
    id: str
    text: str
    limits: str | None = Field(description="Who or what form the order is about, when the drug name does not say so.")
    status: Status | None
    source: Basis | None


class BulkRow(BaseModel):
    line: int = Field(description="Number of the line, from 1.")
    text: str
    on: str | None
    answer: Answer = Field(description="One word for the answer. unread: a name we do not know. bad_date: not checked. " + LIFTED)
    message: str
    not_spelled: bool = Field(False, description="True when a list has too many unknown names and we did not look for close spellings for this line.")
    since: str | None = None
    ask: list[Question] = []
    order: LineOrder | None = None


class BulkAnswer(BaseModel):
    covers_until: str
    orders_read: int
    counts: dict[str, int] = Field(description="Lines for each answer.")
    lines: list[BulkRow]


class OrderRow(BaseModel):
    id: str
    no: str
    date: str
    action: str
    text: str
    form: str | None
    species: str
    age_below: int | None
    limits: str | None = Field(description="Who or what form the order is about, when the drug name does not say so.")
    status: Status
    since: str
    via: Step | None = Field(description="For a search by order number: the step that carries this number, when it is not the number of the order itself.")


class OrderList(BaseModel):
    total: int
    page: int
    per_page: int
    on: str | None
    covers_until: str
    orders: list[OrderRow]


class ChainStep(BaseModel):
    date: str
    what: str
    no: str | None = Field(description="Number of the order or of the court case.")
    source_title: str
    source_url: str
    page: int | None
    read_by: str
    how_read: str = Field(description="How this line was read, in words.")
    waiting: bool = Field(description="true when this line was read once and waits for a check.")
    file: str | None = Field(description="Name of the file we read.")
    sha256: str | None = Field(description="Fingerprint of that file.")


class Order(BaseModel):
    id: str
    no: str
    date: str
    action: str
    text: str
    ingredients: list[Ingredient]
    match: str = Field(description="exact: this set of ingredients only. contains: any product with it. contains_with_other: only together with another drug. class: a group of drugs.")
    form: str | None
    species: str
    age_below: int | None
    limits: str | None
    condition_text: str | None
    on: str | None
    status: Status | None = Field(description=f"Status on the day asked for. null when the order did not exist yet. {LIFTED}")
    since: str | None
    open_questions: list[str]
    chain: list[ChainStep]
    page_image: str | None = Field(description="Address of our picture of the page, on this server.")
    page_in_app: str = Field(description="Address of this order in the app, on this server.")
    covers_until: str


class ChangeSource(BaseModel):
    title: str
    url: str
    page: int | None


class ChangedOrder(BaseModel):
    id: str
    text: str
    limits: str | None
    status: Status = Field(description=f"Status today. {LIFTED}")
    page: int | None


class Change(BaseModel):
    date: str = Field(description="Day of the order or judgment, not the day we read it.")
    what: str
    no: str | None
    read_by: str
    waiting: bool
    source: ChangeSource
    orders: list[ChangedOrder]


class ChangeList(BaseModel):
    total: int
    page: int
    per_page: int
    since: str | None
    covers_until: str
    changes: list[Change]


class AskRow(BaseModel):
    id: str
    no: str
    date: str
    text: str
    status: Status | None
    since: str | None
    when: str | None = Field(None, description="Day of the change, in a list of changes.")
    what: str | None = Field(None, description="What changed on that day.")
    source: Basis | None


class Quote(BaseModel):
    no: str | None
    date: str | None
    page: int | None
    title: str | None
    url: str | None
    draft: bool = Field(False, description="true for a proposal that was not an order yet.")
    text: str = Field(description="Words of the order, unchanged.")


class AskAnswer(BaseModel):
    kind: Literal["check", "list", "changes", "quote", "none"] = Field(description="none: the orders do not say.")
    text: str = Field(description="The answer in one or two sentences.")
    total: int = Field(description="Orders that fit. rows shows at most 100 of them.")
    rows: list[AskRow]
    quotes: list[Quote]
    covers_until: str
    on: str | None = Field(None, description="The past day that the question itself names. The answer and the status in each row are for that day. null: they are for today, or for the day sent as on.")


class MessageOut(BaseModel):
    text: str = Field(description="The answer to send back.")
    parts: int = Field(description="Text messages it takes. Never more than 2.")
    result: Literal["MATCH", "CONDITIONAL", "SIMILAR", "NOT_FOUND", "NEED_MORE", "HELP", "ADVICE", "BAD_DATE", "TOO_LONG"] = Field(description="The result of the check. ADVICE is a question for a doctor. BAD_DATE: the message names a day that does not exist, has no year or is still to come.")
    lang: Literal["en", "hi"] = Field(description="Language of this answer.")


class Job(BaseModel):
    job: str = Field(description="Ask for /api/v1/read/{job} until its state is done.")


class ReadField(BaseModel):
    status: Literal["accept", "review", "abstain"] = Field(description="accept, sent to a person, or left unanswered.")
    value: Any
    a: Any = Field(description="First reading.")
    b: Any = Field(description="Second reading.")
    reasons: list[str]
    min_logprob: float | None


class JobState(BaseModel):
    state: Literal["queued", "running", "done", "unknown_page", "error"]
    message: str | None = None
    source: str | None = None
    run: str | None = None
    seconds: float | None = None
    fields: dict[str, ReadField] | None = None


class HeardName(BaseModel):
    name: str
    heard: str
    score: float


class Heard(BaseModel):
    text: str
    names: list[HeardName] = Field(description="Proposals only. The person confirms each name.")
    source: str


class QueueItem(BaseModel):
    doc_id: str
    field: str
    pages: list[str]
    reasons: list[str]
    readings: list[str]
    a: Any
    b: Any
    marked: dict[str, list[list[str | bool]]] = Field(description="Both readings in pieces, with true where they differ.")
    history: list[dict[str, Any]]


class Queue(BaseModel):
    made_up: bool
    run: str | None
    counts: dict[str, int]
    actions: dict[str, str]
    remarks: list[str]
    items: list[QueueItem]


class History(BaseModel):
    history: list[dict[str, Any]]


class Release(BaseModel):
    date: str
    built_on: str
    covers_until: str
    entries: int
    events: int
    sources: int
    by_status: dict[str, int]
    events_sha256: str
    registry_sha256: str
    previous: str | None = Field(description="sha256 of the line before this one.")
    sha256: str = Field(description="sha256 of this line.")


class Releases(BaseModel):
    releases: list[Release]


class Verification(BaseModel):
    ok: bool | None = Field(description="null when there is no release to compare with.")
    releases: int
    last: Release | None
    chain_unbroken: bool | None
    files_match: bool | None
    says: list[str] = Field(description="The result in plain sentences.")
