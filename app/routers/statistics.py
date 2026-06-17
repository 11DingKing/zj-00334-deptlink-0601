from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import Dict, Any, List

from app.core.database import get_db
from app.crud import crud_statistics

router = APIRouter(prefix="/statistics", tags=["统计分析"])


@router.get("/overview", summary="总体概览统计")
def get_overview(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return crud_statistics.get_overall_statistics(db)


@router.get("/by-department", summary="按部门统计（承接量、按时完成率）")
def get_by_department(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    return crud_statistics.get_dept_statistics(db)


@router.get("/by-task-type", summary="按任务类型统计（承接量、完成率）")
def get_by_task_type(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    return crud_statistics.get_task_type_statistics(db)


@router.get("/flow-duration", summary="跨部门协办平均流转时长统计")
def get_flow_duration(db: Session = Depends(get_db)) -> List[Dict[str, Any]]:
    return crud_statistics.get_flow_duration_statistics(db)


@router.get("/dashboard", summary="仪表盘综合统计")
def get_dashboard(db: Session = Depends(get_db)) -> Dict[str, Any]:
    return {
        "overview": crud_statistics.get_overall_statistics(db),
        "by_department": crud_statistics.get_dept_statistics(db),
        "by_task_type": crud_statistics.get_task_type_statistics(db),
        "flow_duration": crud_statistics.get_flow_duration_statistics(db)
    }
