"""
Traveler Memory & Preferences Router.
Persists preferences into SQLAlchemy `user_preferences` / `users` tables
and supports GET, PUT (create/edit), and DELETE operations for the MemoryAgent.
"""

from datetime import datetime
from typing import Dict, Any, List
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models.db_models import User, UserPreference

router = APIRouter(prefix="/api/preferences", tags=["preferences"])

DEFAULT_USER_ID = "default-traveler"


class UserPreferencesPayload(BaseModel):
    dietary: List[str] = Field(default_factory=lambda: ["Vegetarian / Plant-Forward"])
    transitPreference: str = "Express Rail & Commercial Flight"
    budgetRange: float = 35000.0
    favoriteStyles: List[str] = Field(default_factory=lambda: ["nature", "scenic", "heritage"])
    hotelTier: str = "Comfort (Curated Boutique)"
    pace: str = "Moderate (Balanced Exploration)"


def _ensure_default_user(db: Session) -> User:
    user = db.query(User).filter(User.id == DEFAULT_USER_ID).first()
    if not user:
        user = User(id=DEFAULT_USER_ID, email="traveler@aitrip.local", full_name="AITrip Traveler")
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def _serialize_pref(pref: UserPreference) -> Dict[str, Any]:
    return {
        "dietary": [x.strip() for x in (pref.dietary or "").split(",") if x.strip()],
        "transitPreference": pref.transit_preference or "Express Rail & Commercial Flight",
        "budgetRange": float(pref.budget_range or 35000.0),
        "favoriteStyles": [x.strip() for x in (pref.favorite_styles or "").split(",") if x.strip()],
        "hotelTier": pref.hotel_tier or "Comfort (Curated Boutique)",
        "pace": pref.pace or "Moderate (Balanced Exploration)",
        "persistedInDb": True,
        "updatedAt": pref.updated_at.isoformat() if pref.updated_at else datetime.utcnow().isoformat(),
    }


@router.get("")
async def get_preferences(db: Session = Depends(get_db)):
    _ensure_default_user(db)
    pref = db.query(UserPreference).filter(UserPreference.user_id == DEFAULT_USER_ID).first()
    if not pref:
        pref = UserPreference(
            id=f"pref-{DEFAULT_USER_ID}",
            user_id=DEFAULT_USER_ID,
            dietary="Vegetarian / Plant-Forward",
            transit_preference="Express Rail & Commercial Flight",
            budget_range=35000.0,
            favorite_styles="Nature & Scenic, Heritage & Culture",
            hotel_tier="Comfort (Curated Boutique)",
            pace="Moderate (Balanced Exploration)",
        )
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return _serialize_pref(pref)


@router.put("")
async def update_preferences(payload: UserPreferencesPayload, db: Session = Depends(get_db)):
    _ensure_default_user(db)
    pref = db.query(UserPreference).filter(UserPreference.user_id == DEFAULT_USER_ID).first()
    dietary_str = ", ".join(payload.dietary)
    styles_str = ", ".join(payload.favoriteStyles)
    if not pref:
        pref = UserPreference(
            id=f"pref-{DEFAULT_USER_ID}",
            user_id=DEFAULT_USER_ID,
            dietary=dietary_str,
            transit_preference=payload.transitPreference,
            budget_range=payload.budgetRange,
            favorite_styles=styles_str,
            hotel_tier=payload.hotelTier,
            pace=payload.pace,
        )
        db.add(pref)
    else:
        pref.dietary = dietary_str
        pref.transit_preference = payload.transitPreference
        pref.budget_range = payload.budgetRange
        pref.favorite_styles = styles_str
        pref.hotel_tier = payload.hotelTier
        pref.pace = payload.pace
    db.commit()
    db.refresh(pref)
    return {"status": "saved", "preferences": _serialize_pref(pref)}


@router.delete("")
async def reset_or_delete_preferences(db: Session = Depends(get_db)):
    pref = db.query(UserPreference).filter(UserPreference.user_id == DEFAULT_USER_ID).first()
    if pref:
        db.delete(pref)
        db.commit()
    return {"status": "deleted", "persistedInDb": False}
