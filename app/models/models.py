from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, Enum, Boolean, Date
from sqlalchemy.orm import relationship

from app.core.database import Base
import enum


class DepartmentType(str, enum.Enum):
    TRAFFIC_POLICE = "traffic_police"
    HOUSING = "housing"
    FINANCE = "finance"


class MainTaskStatus(str, enum.Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class SubTaskStatus(str, enum.Enum):
    UNASSIGNED = "unassigned"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    OVERDUE = "overdue"
    RETURNED = "returned"


class TransferType(str, enum.Enum):
    RETURN = "return"
    REASSIGN = "reassign"


class TaskType(str, enum.Enum):
    ZEBRA_CROSSING = "zebra_crossing"
    ROAD_MAINTENANCE = "road_maintenance"
    TRAFFIC_FACILITY = "traffic_facility"
    OTHER = "other"


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    code = Column(String(50), unique=True, nullable=False)
    type = Column(Enum(DepartmentType), nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    users = relationship("User", back_populates="department")
    assigned_subtasks = relationship("SubTask", back_populates="assigned_department")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False)
    name = Column(String(50), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id"))
    created_at = Column(DateTime, default=datetime.utcnow)

    department = relationship("Department", back_populates="users")
    initiated_tasks = relationship("MainTask", back_populates="initiator")
    claimed_subtasks = relationship("SubTask", back_populates="claimed_user")
    progress_records = relationship("TaskProgress", back_populates="operator")
    messages = relationship("TaskMessage", back_populates="sender")


class MainTask(Base):
    __tablename__ = "main_tasks"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    task_type = Column(Enum(TaskType), nullable=False)
    status = Column(Enum(MainTaskStatus), default=MainTaskStatus.PENDING, nullable=False)
    deadline = Column(DateTime, nullable=False)
    location = Column(String(300), nullable=True)
    initiator_id = Column(Integer, ForeignKey("users.id"))
    initiator_dept_id = Column(Integer, ForeignKey("departments.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    initiator = relationship("User", back_populates="initiated_tasks")
    sub_tasks = relationship("SubTask", back_populates="main_task", cascade="all, delete-orphan")
    messages = relationship("TaskMessage", back_populates="main_task", cascade="all, delete-orphan")


class SubTask(Base):
    __tablename__ = "sub_tasks"

    id = Column(Integer, primary_key=True, index=True)
    main_task_id = Column(Integer, ForeignKey("main_tasks.id"), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    status = Column(Enum(SubTaskStatus), default=SubTaskStatus.UNASSIGNED, nullable=False)
    assigned_department_id = Column(Integer, ForeignKey("departments.id"))
    assigned_dept_type = Column(Enum(DepartmentType), nullable=False)
    claimed_user_id = Column(Integer, ForeignKey("users.id"))
    deadline = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    claimed_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    is_overdue = Column(Boolean, default=False)
    final_opinion = Column(Text, nullable=True)
    transfer_count = Column(Integer, default=0)
    return_reason = Column(Text, nullable=True)

    main_task = relationship("MainTask", back_populates="sub_tasks")
    assigned_department = relationship("Department", back_populates="assigned_subtasks")
    claimed_user = relationship("User", back_populates="claimed_subtasks")
    progress_records = relationship("TaskProgress", back_populates="sub_task", cascade="all, delete-orphan")
    transfer_records = relationship("TaskTransfer", back_populates="sub_task", cascade="all, delete-orphan")


class TaskProgress(Base):
    __tablename__ = "task_progress"

    id = Column(Integer, primary_key=True, index=True)
    sub_task_id = Column(Integer, ForeignKey("sub_tasks.id"), nullable=False)
    operator_id = Column(Integer, ForeignKey("users.id"))
    progress_percent = Column(Integer, default=0)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    sub_task = relationship("SubTask", back_populates="progress_records")
    operator = relationship("User", back_populates="progress_records")


class TaskMessage(Base):
    __tablename__ = "task_messages"

    id = Column(Integer, primary_key=True, index=True)
    main_task_id = Column(Integer, ForeignKey("main_tasks.id"), nullable=False)
    sub_task_id = Column(Integer, ForeignKey("sub_tasks.id"), nullable=True)
    sender_id = Column(Integer, ForeignKey("users.id"))
    receiver_dept_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_read = Column(Boolean, default=False)

    main_task = relationship("MainTask", back_populates="messages")
    sender = relationship("User", back_populates="messages")
    receiver_dept = relationship("Department", foreign_keys=[receiver_dept_id])


class TaskTransfer(Base):
    __tablename__ = "task_transfers"

    id = Column(Integer, primary_key=True, index=True)
    sub_task_id = Column(Integer, ForeignKey("sub_tasks.id"), nullable=False)
    main_task_id = Column(Integer, ForeignKey("main_tasks.id"), nullable=False)
    transfer_type = Column(Enum(TransferType), nullable=False)
    from_department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    to_department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    operator_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reason = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    sub_task = relationship("SubTask", back_populates="transfer_records")
    main_task = relationship("MainTask")
    from_department = relationship("Department", foreign_keys=[from_department_id])
    to_department = relationship("Department", foreign_keys=[to_department_id])
    operator = relationship("User", foreign_keys=[operator_id])
