from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional

from app.core.database import get_db
from app.schemas.schemas import User, UserCreate
from app.crud import crud_user

router = APIRouter(prefix="/users", tags=["用户管理"])


@router.get("", response_model=List[User], summary="获取用户列表")
def list_users(
    skip: int = 0,
    limit: int = 100,
    dept_id: Optional[int] = None,
    db: Session = Depends(get_db)
):
    return crud_user.get_users(db, skip=skip, limit=limit, dept_id=dept_id)


@router.get("/{user_id}", response_model=User, summary="获取用户详情")
def get_user(user_id: int, db: Session = Depends(get_db)):
    user = crud_user.get_user(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    return user


@router.post("", response_model=User, summary="创建用户")
def create_user(user_in: UserCreate, db: Session = Depends(get_db)):
    existing = crud_user.get_user_by_username(db, user_in.username)
    if existing:
        raise HTTPException(status_code=400, detail="用户名已存在")
    return crud_user.create_user(db, user_in)
