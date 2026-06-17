from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func, and_
from typing import List, Dict, Any

from app.models.models import (
    MainTask, SubTask, Department, MainTaskStatus,
    SubTaskStatus, TaskType, DepartmentType
)
from app.utils.task_utils import check_and_update_overdue


TASK_TYPE_NAMES = {
    "zebra_crossing": "斑马线改造",
    "road_maintenance": "道路维护",
    "traffic_facility": "交通设施",
    "other": "其他"
}

DEPT_TYPE_NAMES = {
    "traffic_police": "交管部门",
    "housing": "住建部门",
    "finance": "财政部门"
}


def get_overall_statistics(db: Session) -> Dict[str, Any]:
    check_and_update_overdue(db)

    total_main = db.query(func.count(MainTask.id)).scalar()
    in_progress_main = db.query(func.count(MainTask.id)).filter(
        MainTask.status.in_([MainTaskStatus.PENDING, MainTaskStatus.IN_PROGRESS])
    ).scalar()
    completed_main = db.query(func.count(MainTask.id)).filter(
        MainTask.status == MainTaskStatus.COMPLETED
    ).scalar()
    overdue_main = db.query(func.count(MainTask.id)).filter(
        MainTask.id.in_(
            db.query(SubTask.main_task_id).filter(
                SubTask.is_overdue == True
            ).distinct()
        )
    ).scalar()

    total_sub = db.query(func.count(SubTask.id)).scalar()

    durations = db.query(
        func.julianday(MainTask.completed_at) - func.julianday(MainTask.created_at)
    ).filter(
        MainTask.status == MainTaskStatus.COMPLETED,
        MainTask.completed_at.isnot(None)
    ).all()

    avg_hours = 0.0
    if durations:
        total_days = sum(d[0] for d in durations if d[0] is not None)
        avg_hours = (total_days / len(durations)) * 24 if durations else 0

    return {
        "total_main_tasks": total_main or 0,
        "in_progress_tasks": in_progress_main or 0,
        "completed_tasks": completed_main or 0,
        "overdue_tasks": overdue_main or 0,
        "total_sub_tasks": total_sub or 0,
        "avg_flow_duration_hours": round(avg_hours, 2)
    }


def get_dept_statistics(db: Session) -> List[Dict[str, Any]]:
    check_and_update_overdue(db)
    depts = db.query(Department).all()
    result = []

    for dept in depts:
        subtasks = db.query(SubTask).filter(
            SubTask.assigned_department_id == dept.id
        ).all()

        total = len(subtasks)
        completed_on_time = sum(
            1 for st in subtasks
            if st.status == SubTaskStatus.COMPLETED
            and st.completed_at
            and st.completed_at <= st.deadline
        )
        completed_overdue = sum(
            1 for st in subtasks
            if st.status == SubTaskStatus.COMPLETED
            and (st.is_overdue or (st.completed_at and st.completed_at > st.deadline))
        )
        in_progress_count = sum(
            1 for st in subtasks
            if st.status in [SubTaskStatus.ASSIGNED, SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]
        )

        on_time_rate = 0.0
        if total > 0:
            on_time_rate = round((completed_on_time / total) * 100, 2)

        result.append({
            "department_id": dept.id,
            "department_name": dept.name,
            "department_type": DEPT_TYPE_NAMES.get(dept.type.value, dept.type.value),
            "total_tasks": total,
            "completed_on_time": completed_on_time,
            "completed_overdue": completed_overdue,
            "in_progress": in_progress_count,
            "on_time_rate": on_time_rate
        })

    return result


def get_task_type_statistics(db: Session) -> List[Dict[str, Any]]:
    result = []
    for tt in TaskType:
        total = db.query(func.count(MainTask.id)).filter(
            MainTask.task_type == tt
        ).scalar() or 0
        completed = db.query(func.count(MainTask.id)).filter(
            MainTask.task_type == tt,
            MainTask.status == MainTaskStatus.COMPLETED
        ).scalar() or 0
        in_progress = db.query(func.count(MainTask.id)).filter(
            MainTask.task_type == tt,
            MainTask.status.in_([MainTaskStatus.PENDING, MainTaskStatus.IN_PROGRESS])
        ).scalar() or 0

        completion_rate = 0.0
        if total > 0:
            completion_rate = round((completed / total) * 100, 2)

        result.append({
            "task_type": tt.value,
            "task_type_name": TASK_TYPE_NAMES.get(tt.value, tt.value),
            "total_count": total,
            "completed_count": completed,
            "in_progress_count": in_progress,
            "completion_rate": completion_rate
        })

    return result


def get_flow_duration_statistics(db: Session) -> List[Dict[str, Any]]:
    result = []
    for tt in TaskType:
        durations = db.query(
            func.julianday(MainTask.completed_at) - func.julianday(MainTask.created_at)
        ).filter(
            MainTask.task_type == tt,
            MainTask.status == MainTaskStatus.COMPLETED,
            MainTask.completed_at.isnot(None)
        ).all()

        hours_list = [d[0] * 24 for d in durations if d[0] is not None]
        count = len(hours_list)

        if count > 0:
            avg_h = round(sum(hours_list) / count, 2)
            max_h = round(max(hours_list), 2)
            min_h = round(min(hours_list), 2)
        else:
            avg_h = 0.0
            max_h = 0.0
            min_h = 0.0

        result.append({
            "task_type": tt.value,
            "task_type_name": TASK_TYPE_NAMES.get(tt.value, tt.value),
            "avg_duration_hours": avg_h,
            "max_duration_hours": max_h,
            "min_duration_hours": min_h,
            "sample_count": count
        })

    return result
