from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.job import Job
from app.models.profile import Profile
from app.schemas.job_schema import JobResponse
from app.services.matcher_service import build_profile_dict, compute_match_score
from app.services.scraper_service import fetch_real_jobs

router = APIRouter(prefix="/jobs", tags=["Jobs"])


@router.get("/", response_model=list[JobResponse])
def get_jobs(
    min_score: int | None = None,
    location: str | None = None,
    contract_type: str | None = None,
    keyword: str | None = None,
    db: Session = Depends(get_db)
):
    query = db.query(Job)

    if min_score is not None:
        query = query.filter(Job.score >= min_score)

    if location:
        query = query.filter(Job.location.ilike(f"%{location}%"))

    if contract_type:
        query = query.filter(Job.contract_type.ilike(f"%{contract_type}%"))

    if keyword:
        query = query.filter(
            or_(
                Job.title.ilike(f"%{keyword}%"),
                Job.description.ilike(f"%{keyword}%"),
                Job.company.ilike(f"%{keyword}%")
            )
        )

    return query.order_by(Job.score.desc()).all()

@router.get("/top", response_model=list[JobResponse])
def get_top_jobs(limit: int = 5, db: Session = Depends(get_db)):
    if limit < 1:
        raise HTTPException(status_code=400, detail="La valeur de limit doit être supérieure à 0")

    return db.query(Job).order_by(Job.score.desc()).limit(limit).all()

@router.get("/{job_id}", response_model=JobResponse)
def get_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Offre introuvable")
    return job


@router.post("/scrape", response_model=list[JobResponse])
def scrape_jobs(db: Session = Depends(get_db)):
    profile = db.query(Profile).order_by(Profile.id.desc()).first()
    if not profile:
        raise HTTPException(status_code=400, detail="Aucun profil trouvé. Crée d'abord un profil.")

    profile_dict = build_profile_dict(profile)
    scraped_jobs = fetch_real_jobs()
    saved_jobs = []

    for item in scraped_jobs:
        item["score"] = compute_match_score(item, profile_dict)
        item["status"] = "new"

        existing_job = db.query(Job).filter(Job.url == item["url"]).first()

        if existing_job:
            existing_job.title = item["title"]
            existing_job.company = item["company"]
            existing_job.location = item["location"]
            existing_job.contract_type = item["contract_type"]
            existing_job.source = item["source"]
            existing_job.description = item["description"]
            existing_job.score = item["score"]
            existing_job.status = item["status"]
            db.commit()
            db.refresh(existing_job)
            saved_jobs.append(existing_job)
            continue

        job = Job(**item)
        db.add(job)
        db.commit()
        db.refresh(job)
        saved_jobs.append(job)

    return saved_jobs


@router.post("/rescore", response_model=list[JobResponse])
def rescore_jobs(db: Session = Depends(get_db)):
    profile = db.query(Profile).order_by(Profile.id.desc()).first()
    if not profile:
        raise HTTPException(status_code=400, detail="Aucun profil trouvé. Crée d'abord un profil.")

    profile_dict = build_profile_dict(profile)
    jobs = db.query(Job).all()

    for job in jobs:
        job_data = {
            "title": job.title,
            "description": job.description,
            "location": job.location,
            "contract_type": job.contract_type,
        }
        job.score = compute_match_score(job_data, profile_dict)

    db.commit()
    return db.query(Job).order_by(Job.score.desc()).all()