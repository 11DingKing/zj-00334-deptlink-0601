from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.core.database import get_db
from app.schemas.schemas import Department, DepartmentCreate
from app.crud import crud_department

router = APIRouter(prefix="/departments", tags=["部门管理"])


@router.get("", response_model=List[Department], summary="获取部门列表")
def list_departments(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return crud_department.get_departments(db, skip=skip, limit=limit)


@router.get("/{dept_id}", response_model=Department, summary="获取部门详情")
def get_department(dept_id: int, db: Session = Depends(get_db)):
    dept = crud_department.get_department(db, dept_id)
    if not dept:
        raise HTTPException(status_code=404, detail="部门不存在")
    return dept


@router.post("", response_model=Department, summary="创建部门")
def create_department(dept_in: DepartmentCreate, db: Session = Depends(get_db)):
    existing = crud_department.get_department_by_code(db, dept_in.code)
    if existing:
        raise HTTPException(status_code=400, detail="部门编码已存在")
    return crud_department.create_department(db, dept_in)
