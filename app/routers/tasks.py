from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from app.core.database import get_db
from app.models.models import MainTaskStatus
from app.schemas.schemas import (
    MainTask, MainTaskCreate, MainTaskDetail, CompleteMainTaskRequest,
    SubTask, SubTaskDetail, ClaimSubTaskRequest, SubTaskProgressRequest,
    CompleteSubTaskRequest, TaskProgress, TaskProgressCreate,
    TaskMessage, TaskMessageCreate
)
from app.crud import crud_task, crud_user

router = APIRouter(prefix="/tasks", tags=["任务管理"])


@router.post("", response_model=MainTask, summary="创建联动主任务")
def create_task(task_in: MainTaskCreate, db: Session = Depends(get_db)):
    initiator = crud_user.get_user(db, task_in.initiator_id)
    if not initiator:
        raise HTTPException(status_code=404, detail="发起人不存在")
    if not task_in.sub_tasks:
        raise HTTPException(status_code=400, detail="必须至少指定一个协办子任务")
    return crud_task.create_main_task(db, task_in)


@router.get("", response_model=List[MainTask], summary="获取主任务列表")
def list_tasks(
    skip: int = 0,
    limit: int = 100,
    status: Optional[MainTaskStatus] = Query(None, description="任务状态筛选"),
    initiator_id: Optional[int] = None,
    task_type: Optional[str] = None,
    db: Session = Depends(get_db)
):
    return crud_task.get_main_tasks(
        db, skip=skip, limit=limit, status=status,
        initiator_id=initiator_id, task_type=task_type
    )


@router.get("/flowing", response_model=List[MainTask], summary="获取正在流转中的联动任务（首页展示）")
def list_flowing_tasks(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):
    return crud_task.get_active_flowing_tasks(db, limit=limit)


@router.get("/{task_id}", response_model=MainTaskDetail, summary="获取主任务详情（含子任务和留言）")
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = crud_task.get_main_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


@router.post("/{task_id}/complete", response_model=MainTask, summary="主办方办结主任务")
def complete_task(task_id: int, req: CompleteMainTaskRequest, db: Session = Depends(get_db)):
    task = crud_task.complete_main_task(db, task_id, req.initiator_id)
    if not task:
        raise HTTPException(
            status_code=400,
            detail="办结失败：任务不存在、非主办方操作或仍有协办子任务未完成"
        )
    return task


@router.get("/{task_id}/subtasks", response_model=List[SubTask], summary="获取主任务下的所有子任务")
def list_task_subtasks(task_id: int, db: Session = Depends(get_db)):
    task = crud_task.get_main_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task.sub_tasks


@router.get("/subtasks/{subtask_id}", response_model=SubTaskDetail, summary="获取子任务详情（含进展记录）")
def get_subtask(subtask_id: int, db: Session = Depends(get_db)):
    subtask = crud_task.get_subtask(db, subtask_id)
    if not subtask:
        raise HTTPException(status_code=404, detail="子任务不存在")
    return subtask


@router.post("/subtasks/{subtask_id}/claim", response_model=SubTask, summary="协办方认领子任务")
def claim_subtask(
    subtask_id: int,
    req: ClaimSubTaskRequest,
    db: Session = Depends(get_db)
):
    user = crud_user.get_user(db, req.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    subtask = crud_task.claim_subtask(db, subtask_id, req.user_id, user.department_id)
    if not subtask:
        raise HTTPException(
            status_code=400,
            detail="认领失败：子任务不存在、部门不匹配或状态不允许认领"
        )
    return subtask


@router.post("/subtasks/{subtask_id}/progress", response_model=TaskProgress, summary="回填子任务进展")
def add_subtask_progress(
    subtask_id: int,
    req: SubTaskProgressRequest,
    db: Session = Depends(get_db)
):
    progress_in = TaskProgressCreate(
        sub_task_id=subtask_id,
        progress_percent=req.progress_percent,
        content=req.content,
        operator_id=req.operator_id
    )
    progress = crud_task.add_subtask_progress(db, progress_in)
    if not progress:
        raise HTTPException(
            status_code=400,
            detail="进展回填失败：子任务不存在、非认领人操作或状态不允许回填"
        )
    return progress


@router.post("/subtasks/{subtask_id}/complete", response_model=SubTask, summary="协办方办结子任务（提交办理意见）")
def complete_subtask(
    subtask_id: int,
    req: CompleteSubTaskRequest,
    db: Session = Depends(get_db)
):
    subtask = crud_task.complete_subtask(db, subtask_id, req.operator_id, req.final_opinion)
    if not subtask:
        raise HTTPException(
            status_code=400,
            detail="办结失败：子任务不存在、非认领人操作或状态不允许办结"
        )
    return subtask


@router.post("/{task_id}/messages", response_model=TaskMessage, summary="协办方之间留言交接")
def create_message(
    task_id: int,
    msg_in: TaskMessageCreate,
    db: Session = Depends(get_db)
):
    if msg_in.main_task_id != task_id:
        raise HTTPException(status_code=400, detail="主任务ID不匹配")
    msg = crud_task.create_task_message(db, msg_in)
    if not msg:
        raise HTTPException(status_code=404, detail="主任务不存在")
    return msg


@router.get("/{task_id}/messages", response_model=List[TaskMessage], summary="获取任务留言列表")
def list_messages(
    task_id: int,
    skip: int = 0,
    limit: int = 200,
    db: Session = Depends(get_db)
):
    task = crud_task.get_main_task(db, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="任务不存在")
    return crud_task.get_task_messages(db, task_id, skip=skip, limit=limit)


@router.post("/messages/{message_id}/read", response_model=TaskMessage, summary="标记留言已读")
def mark_message_read(message_id: int, db: Session = Depends(get_db)):
    msg = crud_task.mark_message_read(db, message_id)
    if not msg:
        raise HTTPException(status_code=404, detail="留言不存在")
    return msg
