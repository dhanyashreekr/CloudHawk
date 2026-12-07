from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services import runtime_settings as rs
from app.websocket.manager import manager

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
def get_all(db: Session = Depends(get_db)):
    return rs.load(db)


@router.patch("")
def patch(body: rs.SettingsPatch, db: Session = Depends(get_db)):
    try:
        out = rs.update(db, body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    manager.publish("settings_updated", {"changed": sorted(body.model_dump(exclude_unset=True))})
    return out
