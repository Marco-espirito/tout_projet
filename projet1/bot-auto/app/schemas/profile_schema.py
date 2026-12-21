from datetime import datetime
from pydantic import BaseModel, ConfigDict


class ProfileBase(BaseModel):
    full_name: str
    email: str
    phone: str | None = None
    location: str | None = None
    job_titles: str
    skills: str
    contract_types: str
    experience_level: str = "junior"
    salary_min: int | None = None
    excluded_keywords: str | None = None


class ProfileCreate(ProfileBase):
    pass


class ProfileResponse(ProfileBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)