from sqlalchemy.orm import Session
from typing import List, Optional

from app.models.models import User
from app.schemas.schemas import UserCreate


def get_user(db: Session, user_id: int) -> Optional[User]:
    return db.query(User).filter(User.id == user_id).first()


def get_user_by_username(db: Session, username: str) -> Optional[User]:
    return db.query(User).filter(User.username == username).first()


def get_users(db: Session, skip: int = 0, limit: int = 100, dept_id: Optional[int] = None) -> List[User]:
    query = db.query(User)
    if dept_id:
        query = query.filter(User.department_id == dept_id)
    return query.offset(skip).limit(limit).all()


def create_user(db: Session, user_in: UserCreate) -> User:
    db_user = User(
        username=user_in.username,
        name=user_in.name,
        department_id=user_in.department_id
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


def get_users_by_dept(db: Session, dept_id: int) -> List[User]:
    return db.query(User).filter(User.department_id == dept_id).all()
