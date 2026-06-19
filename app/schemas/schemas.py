from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field

from app.models.models import DepartmentType, TaskType


class DepartmentBase(BaseModel):
    name: str = Field(..., max_length=100, description="部门名称")
    code: str = Field(..., max_length=50, description="部门编码")
    type: DepartmentType
    description: Optional[str] = None


class DepartmentCreate(DepartmentBase):
    pass


class Department(DepartmentBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class UserBase(BaseModel):
    username: str = Field(..., max_length=50, description="用户名")
    name: str = Field(..., max_length=50, description="姓名")
    department_id: int


class UserCreate(UserBase):
    pass


class User(UserBase):
    id: int
    department: Optional[Department] = None
    created_at: datetime

    class Config:
        from_attributes = True


class SubTaskBase(BaseModel):
    title: str = Field(..., max_length=200)
    description: str
    assigned_dept_type: DepartmentType
    deadline: datetime


class SubTaskCreate(SubTaskBase):
    pass


class SubTask(SubTaskBase):
    id: int
    main_task_id: int
    status: str
    assigned_department_id: Optional[int] = None
    assigned_department: Optional[Department] = None
    claimed_user_id: Optional[int] = None
    claimed_user: Optional[User] = None
    is_overdue: bool = False
    final_opinion: Optional[str] = None
    transfer_count: int = 0
    return_reason: Optional[str] = None
    created_at: datetime
    claimed_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class SubTaskDetail(SubTask):
    progress_records: List["TaskProgress"] = []
    transfer_records: List["TaskTransfer"] = []


class TaskProgressBase(BaseModel):
    sub_task_id: int
    progress_percent: int = Field(..., ge=0, le=100)
    content: str


class TaskProgressCreate(TaskProgressBase):
    operator_id: int


class TaskProgress(TaskProgressBase):
    id: int
    operator: Optional[User] = None
    created_at: datetime

    class Config:
        from_attributes = True


class MainTaskBase(BaseModel):
    title: str = Field(..., max_length=200, description="任务标题")
    description: str = Field(..., description="任务描述")
    task_type: TaskType
    deadline: datetime
    location: Optional[str] = None


class MainTaskCreate(MainTaskBase):
    initiator_id: int
    initiator_dept_id: int
    sub_tasks: List[SubTaskCreate] = Field(..., description="协办子任务列表")


class MainTask(MainTaskBase):
    id: int
    status: str
    initiator_id: int
    initiator: Optional[User] = None
    initiator_dept_id: int
    created_at: datetime
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class MainTaskDetail(MainTask):
    sub_tasks: List[SubTask] = []
    messages: List["TaskMessage"] = []


class TaskMessageBase(BaseModel):
    main_task_id: int
    sub_task_id: Optional[int] = None
    content: str


class TaskMessageCreate(TaskMessageBase):
    sender_id: int
    receiver_dept_id: Optional[int] = None


class TaskMessage(TaskMessageBase):
    id: int
    sender: Optional[User] = None
    receiver_dept: Optional[Department] = None
    is_read: bool = False
    created_at: datetime

    class Config:
        from_attributes = True


class ClaimSubTaskRequest(BaseModel):
    user_id: int


class SubTaskProgressRequest(BaseModel):
    progress_percent: int = Field(..., ge=0, le=100)
    content: str
    operator_id: int


class CompleteSubTaskRequest(BaseModel):
    final_opinion: str
    operator_id: int


class CompleteMainTaskRequest(BaseModel):
    initiator_id: int


class DeptStatistics(BaseModel):
    department_id: int
    department_name: str
    department_type: str
    total_tasks: int
    completed_on_time: int
    completed_overdue: int
    in_progress: int
    on_time_rate: float


class TaskTypeStatistics(BaseModel):
    task_type: str
    task_type_name: str
    total_count: int
    completed_count: int
    in_progress_count: int
    completion_rate: float


class FlowDurationStatistics(BaseModel):
    task_type: str
    avg_duration_hours: float
    max_duration_hours: float
    min_duration_hours: float
    sample_count: int


class OverallStatistics(BaseModel):
    total_main_tasks: int
    in_progress_tasks: int
    completed_tasks: int
    overdue_tasks: int
    total_sub_tasks: int
    avg_flow_duration_hours: float


class TaskTransferBase(BaseModel):
    sub_task_id: int
    transfer_type: str
    reason: str


class TaskTransferCreate(TaskTransferBase):
    main_task_id: int
    operator_id: int
    from_department_id: Optional[int] = None
    to_department_id: Optional[int] = None


class TaskTransfer(TaskTransferBase):
    id: int
    main_task_id: int
    operator_id: int
    operator: Optional[User] = None
    from_department_id: Optional[int] = None
    from_department: Optional[Department] = None
    to_department_id: Optional[int] = None
    to_department: Optional[Department] = None
    created_at: datetime

    class Config:
        from_attributes = True


class ReturnSubTaskRequest(BaseModel):
    user_id: int
    reason: str


class ReassignSubTaskRequest(BaseModel):
    initiator_id: int
    to_department_id: int
    reason: str


class SubTaskProgressItem(BaseModel):
    sub_task_id: int
    sub_task_title: str
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    status: str
    progress_percent: int


class MainTaskProgressBoard(BaseModel):
    main_task_id: int
    main_task_title: str
    total_subtasks: int
    completed_subtasks: int
    in_progress_subtasks: int
    pending_subtasks: int
    overall_progress_percent: float
    subtask_progress_list: List[SubTaskProgressItem]


SubTaskDetail.model_rebuild()
MainTaskDetail.model_rebuild()
