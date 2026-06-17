from sqlalchemy.orm import Session
from typing import List, Optional

from app.models.models import Department, DepartmentType
from app.schemas.schemas import DepartmentCreate


def get_department(db: Session, dept_id: int) -> Optional[Department]:
    return db.query(Department).filter(Department.id == dept_id).first()


def get_department_by_code(db: Session, code: str) -> Optional[Department]:
    return db.query(Department).filter(Department.code == code).first()


def get_department_by_type(db: Session, dept_type: DepartmentType) -> Optional[Department]:
    return db.query(Department).filter(Department.type == dept_type).first()


def get_departments(db: Session, skip: int = 0, limit: int = 100) -> List[Department]:
    return db.query(Department).offset(skip).limit(limit).all()


def create_department(db: Session, dept_in: DepartmentCreate) -> Department:
    db_dept = Department(
        name=dept_in.name,
        code=dept_in.code,
        type=dept_in.type,
        description=dept_in.description
    )
    db.add(db_dept)
    db.commit()
    db.refresh(db_dept)
    return db_dept
