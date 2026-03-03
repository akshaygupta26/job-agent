"""ResumeContent dataclass — contract between Resume Builder and docx generator."""

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional


@dataclass
class RoleEntry:
    title: str
    dates: str


@dataclass
class ExperienceEntry:
    company: str
    location: str
    tenure: str
    roles: list[RoleEntry]
    bullets: list[str]


@dataclass
class EducationEntry:
    degree: str
    institution: str
    location: str


@dataclass
class TechCategory:
    category: str
    skills: str  # comma-separated string for docx generator


@dataclass
class ProjectEntry:
    name: str
    description: str


@dataclass
class PersonalInfo:
    name: str = "Akshay Gupta"
    location: str = "Mountain View, CA"
    phone: str = "201-423-5616"
    email: str = "akkiannu@gmail.com"
    linkedin: str = "https://www.linkedin.com/in/akshay-gupta-stevens/"
    website: str = "https://akshayg26.vercel.app/"


@dataclass
class SummaryInfo:
    tagline: str = ""
    text: str = ""


@dataclass
class ResumeContent:
    personal: PersonalInfo = field(default_factory=PersonalInfo)
    summary: SummaryInfo = field(default_factory=SummaryInfo)
    core_competencies: list[list[str]] = field(default_factory=list)  # 3-col rows
    experience: list[ExperienceEntry] = field(default_factory=list)
    education: list[EducationEntry] = field(default_factory=list)
    certifications: list[str] = field(default_factory=list)
    technical_proficiencies: list[TechCategory] = field(default_factory=list)
    projects: list[ProjectEntry] = field(default_factory=list)

    # Metadata for scoring (not passed to docx generator)
    selected_bullet_ids: list[str] = field(default_factory=list)
    bullet_scores: dict[str, float] = field(default_factory=dict)
    variation_keys: dict[str, str] = field(default_factory=dict)

    def to_content_dict(self) -> dict:
        """Return dict matching generate_resume.py's expected format."""
        d = {
            "personal": asdict(self.personal),
            "summary": asdict(self.summary),
            "core_competencies": self.core_competencies,
            "experience": [
                {
                    "company": e.company,
                    "location": e.location,
                    "tenure": e.tenure,
                    "roles": [{"title": r.title, "dates": r.dates} for r in e.roles],
                    "bullets": e.bullets,
                }
                for e in self.experience
            ],
            "education": [asdict(e) for e in self.education],
            "certifications": self.certifications,
            "technical_proficiencies": [asdict(t) for t in self.technical_proficiencies],
        }
        if self.projects:
            d["projects"] = [asdict(p) for p in self.projects]
        return d

    def to_full_dict(self) -> dict:
        """Return content dict plus metadata for scoring."""
        d = self.to_content_dict()
        d["_metadata"] = {
            "selected_bullet_ids": self.selected_bullet_ids,
            "bullet_scores": self.bullet_scores,
            "variation_keys": self.variation_keys,
        }
        return d

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump(self.to_full_dict(), f, indent=2)

    @classmethod
    def load(cls, path: str | Path) -> "ResumeContent":
        with open(path) as f:
            data = json.load(f)

        metadata = data.pop("_metadata", {})

        rc = cls(
            personal=PersonalInfo(**data.get("personal", {})),
            summary=SummaryInfo(**data.get("summary", {})),
            core_competencies=data.get("core_competencies", []),
            experience=[
                ExperienceEntry(
                    company=e["company"],
                    location=e["location"],
                    tenure=e["tenure"],
                    roles=[RoleEntry(**r) for r in e["roles"]],
                    bullets=e["bullets"],
                )
                for e in data.get("experience", [])
            ],
            education=[EducationEntry(**e) for e in data.get("education", [])],
            certifications=data.get("certifications", []),
            technical_proficiencies=[TechCategory(**t) for t in data.get("technical_proficiencies", [])],
            projects=[ProjectEntry(**p) for p in data.get("projects", [])],
            selected_bullet_ids=metadata.get("selected_bullet_ids", []),
            bullet_scores=metadata.get("bullet_scores", {}),
            variation_keys=metadata.get("variation_keys", {}),
        )
        return rc
