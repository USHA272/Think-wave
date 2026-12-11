"""Authentication and ecosystem constraint health endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Centre, Question, Topic, User
from app.schemas import EcosystemHealthResponse, LoginRequest, SupabaseHealthResponse, TokenResponse, UserSummary
from app.security import create_access_token, get_current_user, require_roles, verify_password
from app.services.ai_pipeline import check_gemini_status
from app.services.supabase_service import check_supabase_status

router = APIRouter(tags=["auth-and-health"])
settings = get_settings()


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate user by email and password and issue a Bearer JWT."""
    user = db.query(User).filter(User.email == payload.email, User.is_active.is_(True)).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    token = create_access_token(user.id, user.role, email=user.email)
    return TokenResponse(
        access_token=token,
        role=user.role,
        user_id=user.id,
        full_name=user.full_name,
    )


@router.get("/auth/me", response_model=UserSummary)
def get_me(user: User = Depends(get_current_user)) -> UserSummary:
    """Return currently authenticated user profile."""
    return UserSummary(id=user.id, email=user.email, full_name=user.full_name, role=user.role)


@router.get("/health/constraints", response_model=EcosystemHealthResponse)
def get_constraint_health(
    _: User = Depends(require_roles("ADMIN", "AUDITOR")),
    db: Session = Depends(get_db),
) -> EcosystemHealthResponse:
    """Report live counts against all GHOST PAPER ecosystem constraints."""
    total_centres = db.query(func.count(Centre.id)).scalar() or 0
    offline_centres = (
        db.query(func.count(Centre.id)).filter(Centre.connectivity_mode == "OFFLINE").scalar() or 0
    )
    online_centres = total_centres - offline_centres
    total_questions = db.query(func.count(Question.id)).scalar() or 0
    active_setters = (
        db.query(func.count(User.id)).filter(User.role == "SETTER", User.is_active.is_(True)).scalar() or 0
    )
    active_topics = db.query(func.count(Topic.id)).scalar() or 0
    active_trustees = (
        db.query(func.count(User.id)).filter(User.role == "TRUSTEE", User.is_active.is_(True)).scalar() or 0
    )
    offline_pct = round((offline_centres / total_centres) * 100.0, 2) if total_centres else 0.0

    return EcosystemHealthResponse(
        total_centres=total_centres,
        online_centres=online_centres,
        offline_centres=offline_centres,
        offline_percentage=offline_pct,
        total_questions=total_questions,
        target_questions=settings.TOTAL_QUESTIONS,
        active_setters=active_setters,
        target_setters=settings.NUM_SETTERS,
        active_topics=active_topics,
        target_topics=settings.NUM_TOPICS,
        active_trustees=active_trustees,
        required_approvals=settings.REQUIRED_TRUSTEE_APPROVALS,
    )


@router.get("/health/supabase", response_model=SupabaseHealthResponse)
def get_supabase_health(
    _: User = Depends(require_roles("ADMIN", "AUDITOR")),
    db: Session = Depends(get_db),
) -> SupabaseHealthResponse:
    """Inspect live database latency and Supabase Postgres/Storage readiness."""
    return SupabaseHealthResponse(**check_supabase_status(db))


@router.get("/health/ai")
def get_ai_health(
    _: User = Depends(require_roles("ADMIN", "AUDITOR", "SETTER")),
) -> dict:
    """Report live Gemini AI configuration and model status."""
    return check_gemini_status()
