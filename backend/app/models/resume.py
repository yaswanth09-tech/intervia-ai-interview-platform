from datetime import datetime, timezone

from pydantic import BaseModel, Field


class EducationEntry(BaseModel):
    raw_text: str
    institution: str | None = None
    date_range: str | None = None


class ExperienceEntry(BaseModel):
    organization: str | None = None
    date_range: str | None = None
    details: list[str] = []


class ContactInfo(BaseModel):
    email: str | None = None
    phone: str | None = None
    links: list[str] = []


class ProjectEntry(BaseModel):
    name: str
    tech: list[str] = []
    link: str | None = None
    description: str = ""


class ParsedResume(BaseModel):
    skills: list[str] = []
    education: list[EducationEntry] = []
    experience: list[ExperienceEntry] = []
    projects: list[str] = []
    certifications: list[str] = []
    raw_text_length: int = 0
    # new
    contact: ContactInfo = ContactInfo()
    summary: str = ""
    skills_by_type: dict[str, list[str]] = {}
    project_details: list[ProjectEntry] = []
    section_order_found: list[str] = []


class ResumeOut(BaseModel):
    id: str
    user_id: str
    filename: str
    parsed: ParsedResume
    analysis: dict | None = None   # domain, detected_domain, skills with types
    created_at: datetime


class ResumeUpdate(BaseModel):
    """What the user may correct. Anything left out stays unchanged."""
    skills: list[str] | None = None
    domain: str | None = None
    certifications: list[str] | None = None


class ResumeInDB(BaseModel):
    user_id: str
    filename: str
    parsed: ParsedResume
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))