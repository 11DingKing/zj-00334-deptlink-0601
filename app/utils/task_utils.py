from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.models import SubTask, SubTaskStatus, MainTask, MainTaskStatus


def check_and_update_overdue(db: Session, task_id: Optional[int] = None):
    now = datetime.utcnow()
    query = db.query(SubTask).filter(
        SubTask.deadline < now,
        SubTask.status.notin_([SubTaskStatus.COMPLETED]),
        SubTask.is_overdue == False
    )
    if task_id:
        query = query.filter(SubTask.main_task_id == task_id)
    overdue_subtasks = query.all()
    for st in overdue_subtasks:
        st.is_overdue = True
        st.status = SubTaskStatus.OVERDUE
    db.commit()
    return overdue_subtasks


def update_main_task_status(db: Session, main_task_id: int):
    main_task = db.query(MainTask).filter(MainTask.id == main_task_id).first()
    if not main_task:
        return None
    sub_tasks = main_task.sub_tasks
    if not sub_tasks:
        return main_task
    all_completed = all(st.status == SubTaskStatus.COMPLETED for st in sub_tasks)
    any_in_progress = any(
        st.status in [SubTaskStatus.ASSIGNED, SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]
        for st in sub_tasks
    )
    if all_completed and main_task.status != MainTaskStatus.COMPLETED:
        pass
    elif any_in_progress and main_task.status == MainTaskStatus.PENDING:
        main_task.status = MainTaskStatus.IN_PROGRESS
        db.commit()
    return main_task
