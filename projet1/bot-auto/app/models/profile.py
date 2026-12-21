from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from app.database import Base


class Profile(Base):
    __tablename__ = "profiles"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(255), nullable=False)
    email = Column(String(255), nullable=False, unique=True)
    phone = Column(String(50), nullable=True)
    location = Column(String(255), nullable=True)
    job_titles = Column(Text, nullable=False)         # ex: "Data Analyst,Data Engineer,BI Analyst"
    skills = Column(Text, nullable=False)             # ex: "Python,SQL,Power BI,FastAPI"
    contract_types = Column(Text, nullable=False)     # ex: "CDI,Stage,Alternance"
    experience_level = Column(String(50), nullable=False, default="junior")
    salary_min = Column(Integer, nullable=True)
    excluded_keywords = Column(Text, nullable=True)   # ex: "senior,10 ans,expert confirmé"
    created_at = Column(DateTime(timezone=True), server_default=func.now())