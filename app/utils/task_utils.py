from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.models import SubTask, SubTaskStatus, MainTask, MainTaskStatus


def check_and_update_overdue(db: Session, task_id: Optional[int] = None, auto_commit: bool = True):
    now = datetime.utcnow()
    query = db.query(SubTask).filter(
        SubTask.deadline < now,
        SubTask.status.notin_([SubTaskStatus.COMPLETED, SubTaskStatus.RETURNED])
    )
    if task_id:
        query = query.filter(SubTask.main_task_id == task_id)
    overdue_subtasks = query.all()
    updated = []
    for st in overdue_subtasks:
        if st.status != SubTaskStatus.OVERDUE or not st.is_overdue:
            st.is_overdue = True
            st.status = SubTaskStatus.OVERDUE
            updated.append(st)
    if auto_commit and updated:
        db.commit()
    return updated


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
    any_returned = any(st.status == SubTaskStatus.RETURNED for st in sub_tasks)
    status_changed = False
    if all_completed and main_task.status != MainTaskStatus.COMPLETED:
        main_task.status = MainTaskStatus.COMPLETED
        main_task.completed_at = datetime.utcnow()
        status_changed = True
    elif any_in_progress and main_task.status == MainTaskStatus.PENDING:
        main_task.status = MainTaskStatus.IN_PROGRESS
        status_changed = True
    elif any_returned and main_task.status == MainTaskStatus.COMPLETED:
        main_task.status = MainTaskStatus.IN_PROGRESS
        main_task.completed_at = None
        status_changed = True
    if status_changed:
        db.commit()
    return main_task
