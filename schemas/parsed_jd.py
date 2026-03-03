"""ParsedJD dataclass — contract between JD Parser and downstream agents."""

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Optional


@dataclass
class SkillEntry:
    skill: str
    context: str = ""


@dataclass
class ParsedJD:
    company: str = ""
    role_title: str = ""
    location: str = ""
    seniority: str = ""  # junior|mid|senior|staff|principal
    role_type: str = ""  # data_science|analytics|ml_engineering|marketing|product

    required_skills: list[SkillEntry] = field(default_factory=list)
    preferred_skills: list[SkillEntry] = field(default_factory=list)
    domain_keywords: list[str] = field(default_factory=list)
    key_responsibilities: list[str] = field(default_factory=list)
    soft_skills: list[str] = field(default_factory=list)

    years_experience: str = ""
    education: list[str] = field(default_factory=list)
    raw_text: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["required_skills"] = [asdict(s) for s in self.required_skills]
        d["preferred_skills"] = [asdict(s) for s in self.preferred_skills]
        return d

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load(cls, path: str | Path) -> "ParsedJD":
        with open(path) as f:
            data = json.load(f)
        data["required_skills"] = [SkillEntry(**s) for s in data.get("required_skills", [])]
        data["preferred_skills"] = [SkillEntry(**s) for s in data.get("preferred_skills", [])]
        return cls(**data)

    def validate(self) -> list[str]:
        """Return list of validation warnings (empty = valid)."""
        warnings = []
        if not self.company:
            warnings.append("Missing company name")
        if not self.role_title:
            warnings.append("Missing role title")
        if not self.required_skills:
            warnings.append("No required skills extracted")
        if self.seniority and self.seniority not in ("junior", "mid", "senior", "staff", "principal"):
            warnings.append(f"Unknown seniority level: {self.seniority}")
        valid_types = ("data_science", "analytics", "ml_engineering", "marketing", "product")
        if self.role_type and self.role_type not in valid_types:
            warnings.append(f"Unknown role_type: {self.role_type}")
        return warnings
