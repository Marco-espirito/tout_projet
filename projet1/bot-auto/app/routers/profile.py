from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.profile import Profile
from app.schemas.profile_schema import ProfileCreate, ProfileResponse

router = APIRouter(prefix="/profile", tags=["Profile"])


@router.post("/", response_model=ProfileResponse)
def create_profile(profile_data: ProfileCreate, db: Session = Depends(get_db)):
    existing_profile = db.query(Profile).filter(Profile.email == profile_data.email).first()
    if existing_profile:
        raise HTTPException(status_code=400, detail="Un profil avec cet email existe déjà")

    profile = Profile(**profile_data.model_dump())
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/", response_model=list[ProfileResponse])
def get_profiles(db: Session = Depends(get_db)):
    return db.query(Profile).order_by(Profile.id.desc()).all()


@router.get("/{profile_id}", response_model=ProfileResponse)
def get_profile(profile_id: int, db: Session = Depends(get_db)):
    profile = db.query(Profile).filter(Profile.id == profile_id).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profil introuvable")
    return profile