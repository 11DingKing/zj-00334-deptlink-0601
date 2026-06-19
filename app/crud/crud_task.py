from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import update
from typing import List, Optional, Dict, Any

from app.models.models import (
    MainTask, SubTask, MainTaskStatus, SubTaskStatus,
    TaskProgress, TaskMessage, DepartmentType, Department,
    TaskTransfer, TransferType, User
)
from app.schemas.schemas import (
    MainTaskCreate, SubTaskCreate, TaskProgressCreate,
    TaskMessageCreate, TaskTransferCreate,
    MainTaskProgressBoard, SubTaskProgressItem
)
from app.utils.task_utils import check_and_update_overdue, update_main_task_status


def create_main_task(db: Session, task_in: MainTaskCreate) -> MainTask:
    db_task = MainTask(
        title=task_in.title,
        description=task_in.description,
        task_type=task_in.task_type,
        deadline=task_in.deadline,
        location=task_in.location,
        initiator_id=task_in.initiator_id,
        initiator_dept_id=task_in.initiator_dept_id,
        status=MainTaskStatus.PENDING
    )
    db.add(db_task)
    db.flush()

    for st in task_in.sub_tasks:
        dept = db.query(Department).filter(Department.type == st.assigned_dept_type).first()
        dept_id = dept.id if dept else None
        db_subtask = SubTask(
            main_task_id=db_task.id,
            title=st.title,
            description=st.description,
            assigned_dept_type=st.assigned_dept_type,
            assigned_department_id=dept_id,
            deadline=st.deadline,
            status=SubTaskStatus.UNASSIGNED if not dept_id else SubTaskStatus.ASSIGNED
        )
        db.add(db_subtask)

    db.commit()
    db.refresh(db_task)
    return db_task


def get_main_task(db: Session, task_id: int) -> Optional[MainTask]:
    check_and_update_overdue(db, task_id)
    return db.query(MainTask).filter(MainTask.id == task_id).first()


def get_main_tasks(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    status: Optional[MainTaskStatus] = None,
    initiator_id: Optional[int] = None,
    task_type: Optional[str] = None
) -> List[MainTask]:
    query = db.query(MainTask)
    if status:
        query = query.filter(MainTask.status == status)
    if initiator_id:
        query = query.filter(MainTask.initiator_id == initiator_id)
    if task_type:
        query = query.filter(MainTask.task_type == task_type)
    tasks = query.order_by(MainTask.created_at.desc()).offset(skip).limit(limit).all()
    for t in tasks:
        check_and_update_overdue(db, t.id)
    return tasks


def get_active_flowing_tasks(db: Session, limit: int = 20) -> List[MainTask]:
    tasks = db.query(MainTask).filter(
        MainTask.status.in_([MainTaskStatus.PENDING, MainTaskStatus.IN_PROGRESS])
    ).order_by(MainTask.created_at.desc()).limit(limit).all()
    for t in tasks:
        check_and_update_overdue(db, t.id)
    return tasks


def complete_main_task(db: Session, task_id: int, initiator_id: int) -> Optional[MainTask]:
    main_task = get_main_task(db, task_id)
    if not main_task:
        return None
    if main_task.initiator_id != initiator_id:
        return None
    if main_task.status == MainTaskStatus.COMPLETED:
        return main_task
    if main_task.status == MainTaskStatus.CANCELLED:
        return None
    if not main_task.sub_tasks:
        return None
    all_completed = all(st.status == SubTaskStatus.COMPLETED for st in main_task.sub_tasks)
    if not all_completed:
        return None
    main_task.status = MainTaskStatus.COMPLETED
    main_task.completed_at = datetime.utcnow()
    db.commit()
    db.refresh(main_task)
    return main_task


def get_subtask(db: Session, subtask_id: int) -> Optional[SubTask]:
    check_and_update_overdue(db)
    return db.query(SubTask).filter(SubTask.id == subtask_id).first()


def get_subtasks_by_dept(
    db: Session,
    dept_type: Optional[DepartmentType] = None,
    dept_id: Optional[int] = None,
    status: Optional[SubTaskStatus] = None,
    skip: int = 0,
    limit: int = 100
) -> List[SubTask]:
    query = db.query(SubTask)
    if dept_type:
        query = query.filter(SubTask.assigned_dept_type == dept_type)
    if dept_id:
        query = query.filter(SubTask.assigned_department_id == dept_id)
    if status:
        query = query.filter(SubTask.status == status)
    check_and_update_overdue(db)
    return query.order_by(SubTask.created_at.desc()).offset(skip).limit(limit).all()


def claim_subtask(db: Session, subtask_id: int, user_id: int, dept_id: int) -> Optional[SubTask]:
    check_and_update_overdue(db)
    subtask = db.query(SubTask).filter(SubTask.id == subtask_id).first()
    if not subtask:
        return None
    dept = db.query(Department).filter(Department.type == subtask.assigned_dept_type).first()
    if dept and dept.id != dept_id:
        return None
    if subtask.assigned_department_id and subtask.assigned_department_id != dept_id:
        return None
    if subtask.status not in [SubTaskStatus.UNASSIGNED, SubTaskStatus.ASSIGNED, SubTaskStatus.OVERDUE]:
        return None
    is_overdue_state = subtask.status == SubTaskStatus.OVERDUE
    new_status = SubTaskStatus.OVERDUE if is_overdue_state else SubTaskStatus.IN_PROGRESS
    claimable_statuses = [SubTaskStatus.UNASSIGNED, SubTaskStatus.ASSIGNED, SubTaskStatus.OVERDUE]
    stmt = (
        update(SubTask)
        .where(SubTask.id == subtask_id)
        .where(SubTask.status.in_(claimable_statuses))
        .where(SubTask.claimed_user_id.is_(None))
        .values(
            claimed_user_id=user_id,
            assigned_department_id=dept_id,
            claimed_at=datetime.utcnow(),
            status=new_status
        )
        .execution_options(synchronize_session="fetch")
    )
    result = db.execute(stmt)
    db.commit()
    if result.rowcount == 0:
        return None
    db.refresh(subtask)
    update_main_task_status(db, subtask.main_task_id)
    return subtask


def add_subtask_progress(db: Session, progress_in: TaskProgressCreate) -> Optional[TaskProgress]:
    subtask = get_subtask(db, progress_in.sub_task_id)
    if not subtask:
        return None
    if subtask.claimed_user_id != progress_in.operator_id:
        return None
    if subtask.status not in [SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]:
        return None
    main_task_id = subtask.main_task_id
    db_progress = TaskProgress(
        sub_task_id=progress_in.sub_task_id,
        operator_id=progress_in.operator_id,
        progress_percent=progress_in.progress_percent,
        content=progress_in.content
    )
    db.add(db_progress)
    db.flush()
    if progress_in.progress_percent >= 100:
        completable_statuses = [SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]
        stmt = (
            update(SubTask)
            .where(SubTask.id == progress_in.sub_task_id)
            .where(SubTask.status.in_(completable_statuses))
            .where(SubTask.claimed_user_id == progress_in.operator_id)
            .values(
                status=SubTaskStatus.COMPLETED,
                completed_at=datetime.utcnow(),
                is_overdue=False
            )
            .execution_options(synchronize_session="fetch")
        )
        result = db.execute(stmt)
        if result.rowcount == 0:
            db.rollback()
            return None
    db.commit()
    db.refresh(db_progress)
    update_main_task_status(db, main_task_id)
    return db_progress


def complete_subtask(db: Session, subtask_id: int, operator_id: int, final_opinion: str) -> Optional[SubTask]:
    subtask = get_subtask(db, subtask_id)
    if not subtask:
        return None
    if subtask.claimed_user_id != operator_id:
        return None
    if subtask.status not in [SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]:
        return None
    main_task_id = subtask.main_task_id
    completable_statuses = [SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]
    stmt = (
        update(SubTask)
        .where(SubTask.id == subtask_id)
        .where(SubTask.status.in_(completable_statuses))
        .where(SubTask.claimed_user_id == operator_id)
        .values(
            status=SubTaskStatus.COMPLETED,
            completed_at=datetime.utcnow(),
            final_opinion=final_opinion,
            is_overdue=False
        )
        .execution_options(synchronize_session="fetch")
    )
    result = db.execute(stmt)
    if result.rowcount == 0:
        return None
    db_progress = TaskProgress(
        sub_task_id=subtask_id,
        operator_id=operator_id,
        progress_percent=100,
        content=f"任务办结，办理意见：{final_opinion}"
    )
    db.add(db_progress)
    db.commit()
    subtask = db.query(SubTask).filter(SubTask.id == subtask_id).first()
    update_main_task_status(db, main_task_id)
    return subtask


def create_task_message(db: Session, msg_in: TaskMessageCreate) -> Optional[TaskMessage]:
    main_task = get_main_task(db, msg_in.main_task_id)
    if not main_task:
        return None
    db_msg = TaskMessage(
        main_task_id=msg_in.main_task_id,
        sub_task_id=msg_in.sub_task_id,
        sender_id=msg_in.sender_id,
        receiver_dept_id=msg_in.receiver_dept_id,
        content=msg_in.content
    )
    db.add(db_msg)
    db.commit()
    db.refresh(db_msg)
    return db_msg


def get_task_messages(db: Session, main_task_id: int, skip: int = 0, limit: int = 200) -> List[TaskMessage]:
    return db.query(TaskMessage).filter(
        TaskMessage.main_task_id == main_task_id
    ).order_by(TaskMessage.created_at.desc()).offset(skip).limit(limit).all()


def mark_message_read(db: Session, message_id: int) -> Optional[TaskMessage]:
    msg = db.query(TaskMessage).filter(TaskMessage.id == message_id).first()
    if not msg:
        return None
    msg.is_read = True
    db.commit()
    db.refresh(msg)
    return msg


def return_subtask(db: Session, subtask_id: int, user_id: int, dept_id: int, reason: str) -> Optional[SubTask]:
    check_and_update_overdue(db)
    subtask = db.query(SubTask).filter(SubTask.id == subtask_id).first()
    if not subtask:
        return None
    if subtask.claimed_user_id != user_id:
        return None
    if subtask.assigned_department_id != dept_id:
        return None
    if subtask.status not in [SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]:
        return None
    main_task = db.query(MainTask).filter(MainTask.id == subtask.main_task_id).first()
    if not main_task:
        return None

    returnable_statuses = [SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]
    stmt = (
        update(SubTask)
        .where(SubTask.id == subtask_id)
        .where(SubTask.status.in_(returnable_statuses))
        .where(SubTask.claimed_user_id == user_id)
        .values(
            status=SubTaskStatus.RETURNED,
            claimed_user_id=None,
            claimed_at=None,
            return_reason=reason,
            transfer_count=SubTask.transfer_count + 1
        )
        .execution_options(synchronize_session="fetch")
    )
    result = db.execute(stmt)
    if result.rowcount == 0:
        return None

    transfer = TaskTransfer(
        sub_task_id=subtask_id,
        main_task_id=subtask.main_task_id,
        transfer_type=TransferType.RETURN,
        from_department_id=dept_id,
        to_department_id=main_task.initiator_dept_id,
        operator_id=user_id,
        reason=reason
    )
    db.add(transfer)

    msg_content = f"子任务「{subtask.title}」已被退回，退回理由：{reason}"
    task_msg = TaskMessage(
        main_task_id=subtask.main_task_id,
        sub_task_id=subtask_id,
        sender_id=user_id,
        receiver_dept_id=main_task.initiator_dept_id,
        content=msg_content
    )
    db.add(task_msg)

    db.commit()
    db.refresh(subtask)
    update_main_task_status(db, subtask.main_task_id)
    return subtask


def reassign_subtask(db: Session, subtask_id: int, initiator_id: int, to_department_id: int, reason: str) -> Optional[SubTask]:
    check_and_update_overdue(db)
    subtask = db.query(SubTask).filter(SubTask.id == subtask_id).first()
    if not subtask:
        return None
    main_task = db.query(MainTask).filter(MainTask.id == subtask.main_task_id).first()
    if not main_task or main_task.initiator_id != initiator_id:
        return None
    if subtask.status not in [SubTaskStatus.RETURNED, SubTaskStatus.UNASSIGNED, SubTaskStatus.ASSIGNED]:
        return None
    to_dept = db.query(Department).filter(Department.id == to_department_id).first()
    if not to_dept:
        return None

    reassignable_statuses = [SubTaskStatus.RETURNED, SubTaskStatus.UNASSIGNED, SubTaskStatus.ASSIGNED]
    stmt = (
        update(SubTask)
        .where(SubTask.id == subtask_id)
        .where(SubTask.status.in_(reassignable_statuses))
        .values(
            status=SubTaskStatus.ASSIGNED,
            assigned_department_id=to_department_id,
            assigned_dept_type=to_dept.type,
            claimed_user_id=None,
            claimed_at=None,
            return_reason=None,
            transfer_count=SubTask.transfer_count + 1
        )
        .execution_options(synchronize_session="fetch")
    )
    result = db.execute(stmt)
    if result.rowcount == 0:
        return None

    from_dept_id = subtask.assigned_department_id or main_task.initiator_dept_id
    transfer = TaskTransfer(
        sub_task_id=subtask_id,
        main_task_id=subtask.main_task_id,
        transfer_type=TransferType.REASSIGN,
        from_department_id=from_dept_id,
        to_department_id=to_department_id,
        operator_id=initiator_id,
        reason=reason
    )
    db.add(transfer)

    msg_content = f"子任务「{subtask.title}」已被重新指派至贵部门，指派说明：{reason}"
    task_msg = TaskMessage(
        main_task_id=subtask.main_task_id,
        sub_task_id=subtask_id,
        sender_id=initiator_id,
        receiver_dept_id=to_department_id,
        content=msg_content
    )
    db.add(task_msg)

    db.commit()
    db.refresh(subtask)
    update_main_task_status(db, subtask.main_task_id)
    return subtask


def get_subtask_transfers(db: Session, subtask_id: int) -> List[TaskTransfer]:
    return db.query(TaskTransfer).filter(
        TaskTransfer.sub_task_id == subtask_id
    ).order_by(TaskTransfer.created_at.asc()).all()


def get_main_task_progress_board(db: Session, task_id: int) -> Optional[MainTaskProgressBoard]:
    check_and_update_overdue(db, task_id)
    main_task = db.query(MainTask).filter(MainTask.id == task_id).first()
    if not main_task:
        return None

    sub_tasks = main_task.sub_tasks
    total = len(sub_tasks)
    if total == 0:
        return MainTaskProgressBoard(
            main_task_id=task_id,
            main_task_title=main_task.title,
            total_subtasks=0,
            completed_subtasks=0,
            in_progress_subtasks=0,
            pending_subtasks=0,
            overall_progress_percent=0.0,
            subtask_progress_list=[]
        )

    completed = 0
    in_progress = 0
    pending = 0
    total_progress = 0
    subtask_progress_list = []

    for st in sub_tasks:
        latest_progress = db.query(TaskProgress).filter(
            TaskProgress.sub_task_id == st.id
        ).order_by(TaskProgress.created_at.desc()).first()

        progress_percent = 0
        if st.status == SubTaskStatus.COMPLETED:
            progress_percent = 100
            completed += 1
        elif latest_progress:
            progress_percent = latest_progress.progress_percent
            if st.status in [SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]:
                in_progress += 1
            else:
                pending += 1
        elif st.status in [SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]:
            progress_percent = 0
            in_progress += 1
        else:
            pending += 1

        total_progress += progress_percent

        dept_name = None
        dept_id = None
        if st.assigned_department:
            dept_name = st.assigned_department.name
            dept_id = st.assigned_department.id

        subtask_progress_list.append(SubTaskProgressItem(
            sub_task_id=st.id,
            sub_task_title=st.title,
            department_id=dept_id,
            department_name=dept_name,
            status=st.status.value if hasattr(st.status, 'value') else str(st.status),
            progress_percent=progress_percent
        ))

    overall_progress = round((total_progress / total), 2)

    return MainTaskProgressBoard(
        main_task_id=task_id,
        main_task_title=main_task.title,
        total_subtasks=total,
        completed_subtasks=completed,
        in_progress_subtasks=in_progress,
        pending_subtasks=pending,
        overall_progress_percent=overall_progress,
        subtask_progress_list=subtask_progress_list
    )
