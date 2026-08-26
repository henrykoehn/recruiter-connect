from typing import List, Optional
from pydantic import BaseModel, Field


# --- Resume models (trimmed from hiring-agent's models.py: JSON Resume shape
# needed by the vendored PDFHandler, minus scoring-only models like
# CategoryScore/Deductions/GitHubProfile which this project doesn't use) ---


class Location(BaseModel):
    address: Optional[str] = None
    postalCode: Optional[str] = None
    city: Optional[str] = None
    countryCode: Optional[str] = None
    region: Optional[str] = None


class Profile(BaseModel):
    network: Optional[str] = None
    username: Optional[str] = None
    url: str


class Basics(BaseModel):
    name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    url: Optional[str] = None
    summary: Optional[str] = None
    location: Optional[Location] = None
    profiles: Optional[List[Profile]] = None


class Work(BaseModel):
    name: Optional[str] = None
    position: Optional[str] = None
    url: Optional[str] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    summary: Optional[str] = None
    highlights: Optional[List[str]] = None


class Volunteer(BaseModel):
    organization: Optional[str] = None
    position: Optional[str] = None
    url: Optional[str] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    summary: Optional[str] = None
    highlights: Optional[List[str]] = None


class Education(BaseModel):
    institution: Optional[str] = None
    url: Optional[str] = None
    area: Optional[str] = None
    studyType: Optional[str] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    score: Optional[str] = None
    courses: Optional[List[str]] = None


class Award(BaseModel):
    title: Optional[str] = None
    date: Optional[str] = None
    awarder: Optional[str] = None
    summary: Optional[str] = None


class Certificate(BaseModel):
    name: Optional[str] = None
    date: Optional[str] = None
    issuer: Optional[str] = None
    url: Optional[str] = None


class Publication(BaseModel):
    name: Optional[str] = None
    publisher: Optional[str] = None
    releaseDate: Optional[str] = None
    url: Optional[str] = None
    summary: Optional[str] = None


class Skill(BaseModel):
    name: Optional[str] = None
    level: Optional[str] = None
    keywords: Optional[List[str]] = None


class Language(BaseModel):
    language: Optional[str] = None
    fluency: Optional[str] = None


class Interest(BaseModel):
    name: Optional[str] = None
    keywords: Optional[List[str]] = None


class Reference(BaseModel):
    name: Optional[str] = None
    reference: Optional[str] = None


class Project(BaseModel):
    name: Optional[str] = None
    startDate: Optional[str] = None
    endDate: Optional[str] = None
    description: Optional[str] = None
    highlights: Optional[List[str]] = None
    url: Optional[str] = None
    technologies: Optional[List[str]] = None
    skills: Optional[List[str]] = None


class BasicsSection(BaseModel):
    basics: Optional[Basics] = None


class WorkSection(BaseModel):
    work: Optional[List[Work]] = None


class EducationSection(BaseModel):
    education: Optional[List[Education]] = None


class SkillsSection(BaseModel):
    skills: Optional[List[Skill]] = None


class ProjectsSection(BaseModel):
    projects: Optional[List[Project]] = None


class AwardsSection(BaseModel):
    awards: Optional[List[Award]] = None


class JSONResume(BaseModel):
    basics: Optional[Basics] = None
    work: Optional[List[Work]] = None
    volunteer: Optional[List[Volunteer]] = None
    education: Optional[List[Education]] = None
    awards: Optional[List[Award]] = None
    certificates: Optional[List[Certificate]] = None
    publications: Optional[List[Publication]] = None
    skills: Optional[List[Skill]] = None
    languages: Optional[List[Language]] = None
    interests: Optional[List[Interest]] = None
    references: Optional[List[Reference]] = None
    projects: Optional[List[Project]] = None


# --- Recruiter-connect models (new) ---


class RecruiterCandidate(BaseModel):
    """Common shape every recruiter-source adapter normalizes into."""

    name: str
    title: Optional[str] = None
    department: Optional[str] = None
    company: str
    email: Optional[str] = None
    linkedin_url: Optional[str] = None
    confidence: Optional[float] = None  # 0-100; adapter-specific, None if unknown
    source: str  # "hunter" | "manual"
    notes: Optional[str] = None


class RankedRecruiter(BaseModel):
    name: str
    title: Optional[str] = None
    linkedin_url: Optional[str] = None
    email: Optional[str] = None
    fit_score: float = Field(ge=0, le=100)
    rationale: str = Field(min_length=1)
    draft_note: str = Field(min_length=1, max_length=300)


class RankingResult(BaseModel):
    company: str
    candidates: List[RankedRecruiter]


class CandidateJudgment(BaseModel):
    """What we actually ask the LLM to produce per contact — deliberately
    excludes title/linkedin_url/email, which we already have from the source
    RecruiterCandidate and don't trust the LLM to reproduce faithfully (see
    ranking._merge_source_fields). A smaller, no-nullable-fields schema also
    reduces the JSON-grammar failures observed with local models (gemma4) on
    larger candidate batches."""

    name: str
    fit_score: float = Field(ge=0, le=100)
    rationale: str = Field(min_length=1)
    draft_note: str = Field(min_length=1, max_length=300)


class JudgmentBatch(BaseModel):
    candidates: List[CandidateJudgment]
