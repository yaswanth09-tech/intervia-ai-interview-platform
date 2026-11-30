from datetime import datetime

from pydantic import BaseModel


class JDParseRequest(BaseModel):
    jd_text: str


class JDParsed(BaseModel):
    role_title: str | None = None
    required_skills: list[str] = []
    preferred_skills: list[str] = []
    experience_years: dict | None = None
    responsibilities: list[str] = []
    domain: str = "other"


class JDUpdate(BaseModel):
    role_title: str | None = None
    required_skills: list[str] | None = None
    preferred_skills: list[str] | None = None
    domain: str | None = None


class JDOut(BaseModel):
    id: str
    user_id: str
    parsed: JDParsed
    created_at: datetime