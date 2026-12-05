from pydantic import BaseModel, Field, field_validator


class Question(BaseModel):
    question: str = Field(min_length=5, max_length=300)
    options: list[str] = Field(min_length=4, max_length=4)
    correct: int = Field(ge=0, le=3)

    @field_validator("options")
    @classmethod
    def distinct(cls, options):
        cleaned = [option.strip() for option in options]
        if any(not option or len(option) > 120 for option in cleaned):
            raise ValueError("each option needs 1 to 120 characters")
        if len({option.lower() for option in cleaned}) != 4:
            raise ValueError("the four options must be different")
        return cleaned


class Answer(BaseModel):
    choice: int = Field(ge=0, le=3)
    reason: str = Field(max_length=300)
    confidence: int = Field(default=50, ge=0, le=100)  # presentation only; correctness comes from choice


class HostLine(BaseModel):
    line: str = Field(max_length=400)


class FactCheck(BaseModel):
    verified: bool
    note: str = Field(max_length=300)
