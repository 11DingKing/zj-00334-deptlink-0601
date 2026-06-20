# 多部门联动处置系统 — 核心流程与状态流转说明

> 本文档基于项目实际代码逐行梳理，供后续接手人对照源码阅读。  
> 最后更新：2026-06-20

---

## 一、项目结构速览

```
app/
├── core/            # 数据库连接、配置
├── models/models.py # ORM 模型 & 枚举定义（状态的"词汇表"）
├── schemas/schemas.py # Pydantic 请求/响应结构
├── crud/
│   ├── crud_task.py       # 任务全量 CRUD（拆分、认领、回填、退回、转办、办结）
│   ├── crud_department.py # 部门查询
│   ├── crud_statistics.py # 统计（按部门/类型/时长）
│   └── crud_user.py       # 用户查询
├── routers/
│   ├── tasks.py       # 任务 API 路由
│   ├── statistics.py  # 统计 API 路由
│   ├── departments.py # 部门 API 路由
│   └── users.py       # 用户 API 路由
└── utils/
    └── task_utils.py  # 超期检测 & 主任务状态推进（两个核心函数）
```

**关键源文件索引：**

| 关注点 | 文件 | 核心函数 |
|--------|------|----------|
| 主任务拆子任务 | `crud/crud_task.py` | `create_main_task()` |
| 子任务认领 | `crud/crud_task.py` | `claim_subtask()` |
| 进展回填 | `crud/crud_task.py` | `add_subtask_progress()` |
| 子任务办结 | `crud/crud_task.py` | `complete_subtask()` |
| 主任务状态推进 | `utils/task_utils.py` | `update_main_task_status()` |
| 超期标红 | `utils/task_utils.py` | `check_and_update_overdue()` |
| 退回 | `crud/crud_task.py` | `return_subtask()` |
| 转办 | `crud/crud_task.py` | `reassign_subtask()` |
| 主任务办结 | `crud/crud_task.py` | `complete_main_task()` |

---

## 二、主任务如何拆成挂在不同部门类型上的协办子任务

### 2.1 入口

API：`POST /tasks` → 路由 `create_task()` → CRUD `create_main_task()`

请求体 `MainTaskCreate` 结构（见 `schemas.py`）：

```python
class MainTaskCreate(MainTaskBase):
    initiator_id: int           # 发起人
    initiator_dept_id: int      # 发起方部门
    sub_tasks: List[SubTaskCreate]  # 协办子任务列表（至少1条）
```

每条 `SubTaskCreate` 的关键字段：

```python
class SubTaskCreate(SubTaskBase):
    title: str
    description: str
    assigned_dept_type: DepartmentType  # ← 按部门类型挂载，不是按部门ID
    deadline: datetime
```

### 2.2 拆分逻辑（crud_task.py L19-49）

```python
def create_main_task(db, task_in):
    # 1. 创建主任务，初始状态 PENDING
    db_task = MainTask(..., status=MainTaskStatus.PENDING)
    db.add(db_task)
    db.flush()          # 先 flush 拿到主任务 ID

    # 2. 遍历 sub_tasks，按 assigned_dept_type 查找对应部门
    for st in task_in.sub_tasks:
        dept = db.query(Department).filter(Department.type == st.assigned_dept_type).first()
        dept_id = dept.id if dept else None

        # 3. 根据是否找到部门决定子任务初始状态
        db_subtask = SubTask(
            ...,
            assigned_department_id=dept_id,
            status=SubTaskStatus.UNASSIGNED if not dept_id else SubTaskStatus.ASSIGNED
        )
        db.add(db_subtask)

    db.commit()
```

**核心要点：**

1. **绑定方式是"部门类型"而非"部门实例"**：`assigned_dept_type` 是枚举值（`traffic_police` / `housing` / `finance`），创建时再通过 `Department.type == assigned_dept_type` 查出具体部门 ID 填入 `assigned_department_id`。
2. **初始状态二分**：若对应类型的部门在系统中存在 → `ASSIGNED`（已指派）；不存在 → `UNASSIGNED`（待指派）。
3. **主任务创建后状态始终为 `PENDING`**，不管子任务初始状态如何，不会在创建时自动推进为 `IN_PROGRESS`。

### 2.3 部门类型枚举与初始数据对应

| DepartmentType 枚举值 | 初始数据部门 | 职责 |
|----------------------|------------|------|
| `traffic_police` | 市交通管理局 | 交通秩序、交通设施规划 |
| `housing` | 市住房和城乡建设局 | 道路建设改造、施工质量监督 |
| `finance` | 市财政局 | 专项经费预算审核与拨付 |

---

## 三、协办方认领与回填后，主任务状态如何推进

### 3.1 子任务认领（crud_task.py L133-167）

API：`POST /tasks/subtasks/{subtask_id}/claim`

**前置校验：**
- 请求用户的部门必须与子任务的 `assigned_dept_type` 对应的部门一致
- 子任务状态必须在 `[UNASSIGNED, ASSIGNED, OVERDUE]` 之一
- 子任务必须尚未被认领（`claimed_user_id IS NULL`）

**状态变更规则：**

| 认领前子任务状态 | 认领后子任务状态 | 说明 |
|----------------|----------------|------|
| `UNASSIGNED` | `IN_PROGRESS` | 正常认领 |
| `ASSIGNED` | `IN_PROGRESS` | 正常认领 |
| `OVERDUE` | `OVERDUE` | 超期任务认领后仍保持 OVERDUE（不"洗白"） |

**关键实现**：使用带 WHERE 条件的 UPDATE 语句做乐观并发控制，避免多人同时认领：

```python
stmt = (
    update(SubTask)
    .where(SubTask.id == subtask_id)
    .where(SubTask.status.in_(claimable_statuses))
    .where(SubTask.claimed_user_id.is_(None))
    .values(claimed_user_id=user_id, ..., status=new_status)
)
result = db.execute(stmt)
if result.rowcount == 0:  # 没有行被更新 → 已被他人认领
    return None
```

认领成功后立即调用 `update_main_task_status(db, subtask.main_task_id)`。

### 3.2 进展回填（crud_task.py L170-208）

API：`POST /tasks/subtasks/{subtask_id}/progress`

**前置校验：**
- 回填人必须是子任务的 `claimed_user_id`
- 子任务状态必须在 `[IN_PROGRESS, OVERDUE]`

**两种路径：**

| progress_percent | 行为 |
|-----------------|------|
| < 100 | 仅创建 TaskProgress 记录，子任务状态不变 |
| >= 100 | 创建 TaskProgress + 自动将子任务状态置为 COMPLETED，同时设置 `is_overdue=False`、`completed_at=now` |

回填完成后调用 `update_main_task_status(db, main_task_id)`。

### 3.3 子任务办结（crud_task.py L211-247）

API：`POST /tasks/subtasks/{subtask_id}/complete`

与进展回填 progress>=100 的区别在于：此接口额外写入 `final_opinion`（办理意见），并自动生成一条 `progress_percent=100` 的 TaskProgress 记录，内容为 `"任务办结，办理意见：{final_opinion}"`。

办结后同样调用 `update_main_task_status(db, main_task_id)`。

### 3.4 主任务状态推进的核心逻辑（task_utils.py L29-56）

这是整个系统**最绕的部分**——`update_main_task_status()` 在多处被调用，是主任务状态的唯一推进者。

```python
def update_main_task_status(db, main_task_id):
    main_task = db.query(MainTask).filter(MainTask.id == main_task_id).first()
    sub_tasks = main_task.sub_tasks

    # 条件1：所有子任务都 COMPLETED → 主任务推进到 COMPLETED
    all_completed = all(st.status == SubTaskStatus.COMPLETED for st in sub_tasks)

    # 条件2：存在任何 ASSIGNED/IN_PROGRESS/OVERDUE 的子任务
    any_in_progress = any(
        st.status in [SubTaskStatus.ASSIGNED, SubTaskStatus.IN_PROGRESS, SubTaskStatus.OVERDUE]
        for st in sub_tasks
    )

    # 条件3：存在被退回的子任务
    any_returned = any(st.status == SubTaskStatus.RETURNED for st in sub_tasks)

    if all_completed and main_task.status != MainTaskStatus.COMPLETED:
        main_task.status = MainTaskStatus.COMPLETED
        main_task.completed_at = datetime.utcnow()

    elif any_in_progress and main_task.status == MainTaskStatus.PENDING:
        main_task.status = MainTaskStatus.IN_PROGRESS

    elif any_returned and main_task.status == MainTaskStatus.COMPLETED:
        main_task.status = MainTaskStatus.IN_PROGRESS
        main_task.completed_at = None
```

**三条推进规则详解：**

| 规则 | 条件 | 主任务状态变化 | 触发场景 |
|------|------|--------------|---------|
| 规则A | 全部子任务 = COMPLETED | → COMPLETED（设 completed_at） | 最后一个子任务办结时 |
| 规则B | 存在 ASSIGNED/IN_PROGRESS/OVERDUE 子任务 **且** 主任务当前为 PENDING | → IN_PROGRESS | 第一个子任务被认领/指派时 |
| 规则C | 存在 RETURNED 子任务 **且** 主任务当前为 COMPLETED | → IN_PROGRESS（清 completed_at） | 已办结的主任务被子任务退回"撕开" |

**需要注意的边界情况：**

1. **规则B 只在 PENDING→IN_PROGRESS 时触发**：如果主任务已经是 IN_PROGRESS，后续子任务认领不会重复触发。
2. **规则C 是"撕开"逻辑**：已 COMPLETED 的主任务，若某个子任务被退回（RETURNED），主任务会退回 IN_PROGRESS。但注意——正常流程下子任务只有 COMPLETED 后主任务才会变 COMPLETED，而 COMPLETED 的子任务不能退回（退回要求状态为 IN_PROGRESS/OVERDUE），所以这条规则**实际上只有在极端数据不一致时才会触发**，属于防御性逻辑。
3. **全 RETURNED / 全 UNASSIGNED 不会推进**：如果所有子任务都是 RETURNED 或 UNASSIGNED 状态，`all_completed=False`、`any_in_progress=False`、`any_returned=True`，但若主任务当前是 IN_PROGRESS（非 COMPLETED），规则C 不命中，主任务状态不变。
4. **调用时机**：`update_main_task_status()` 只在 `claim_subtask()`、`add_subtask_progress()`、`complete_subtask()`、`return_subtask()`、`reassign_subtask()` 这五个写操作完成后被调用。**读操作不会触发主任务状态推进**。

### 3.5 主任务手动办结（crud_task.py L87-106）

API：`POST /tasks/{task_id}/complete`

这是主办方发起的**显式办结确认**，但前提条件严格：

- 操作人必须是主任务的 `initiator_id`
- 主任务状态不能是 CANCELLED
- **所有子任务必须已经 COMPLETED**

由于 `update_main_task_status()` 已经在最后一个子任务办结时自动将主任务置为 COMPLETED，所以此接口在实际运行中**几乎总是幂等确认**——主任务已经是 COMPLETED，直接返回。

---

## 四、超期标红在哪里、按什么时机触发

### 4.1 核心函数（task_utils.py L9-26）

```python
def check_and_update_overdue(db, task_id=None, auto_commit=True):
    now = datetime.utcnow()
    query = db.query(SubTask).filter(
        SubTask.deadline < now,                              # 已过截止时间
        SubTask.status.notin_([SubTaskStatus.COMPLETED, SubTaskStatus.RETURNED])  # 排除已完成和已退回
    )
    if task_id:
        query = query.filter(SubTask.main_task_id == task_id)

    for st in query.all():
        if st.status != SubTaskStatus.OVERDUE or not st.is_overdue:
            st.is_overdue = True
            st.status = SubTaskStatus.OVERDUE
```

**超期判定条件：**
1. 子任务的 `deadline < 当前时间`
2. 子任务状态不是 COMPLETED，也不是 RETURNED

**标红动作：**
- `is_overdue` 字段置为 `True`（前端据此显示红色标记）
- `status` 置为 `SubTaskStatus.OVERDUE`

**两个条件都满足才更新**：`if st.status != SubTaskStatus.OVERDUE or not st.is_overdue`——避免对已经是 OVERDUE 且 is_overdue=True 的记录做无意义写入。

### 4.2 触发时机——"懒检测"模式

`check_and_update_overdue()` **没有定时任务/后台调度**，而是在每次**读操作**时按需触发：

| 调用位置 | 传入参数 | 说明 |
|---------|---------|------|
| `get_main_task()` | `task_id=task_id` | 查询单个主任务时检查其子任务 |
| `get_main_tasks()` | 遍历每个 task 调用 | 列表查询时逐个检查 |
| `get_active_flowing_tasks()` | 遍历每个 task 调用 | 首页流转任务列表 |
| `get_subtask()` | 不传 task_id（全表扫描） | 查询单个子任务 |
| `get_subtasks_by_dept()` | 不传 task_id（全表扫描） | 按部门查子任务列表 |
| `get_main_task_progress_board()` | `task_id=task_id` | 进度看板 |
| `get_overall_statistics()` | 不传 task_id | 总体统计 |
| `get_dept_statistics()` | 不传 task_id | 部门统计 |
| `claim_subtask()` | 不传 task_id | 认领前先刷新超期 |
| `return_subtask()` | 不传 task_id | 退回前先刷新超期 |
| `reassign_subtask()` | 不传 task_id | 转办前先刷新超期 |

**设计含义**：超期状态不是"事件驱动"而是"读时修复"——数据库里可能存在过了 deadline 但 status 还没更新为 OVERDUE 的子任务，在下次被访问时才会被修正。这意味着：
- 如果一个任务一直没人访问，它的超期状态不会在 deadline 过后立即体现
- 前端轮询列表接口时，超期标记会自然生效
- 写操作（认领、退回、转办）前也会先刷新，避免对已超期但状态未更新的子任务做不当操作

### 4.3 超期任务的行为差异

| 操作 | 正常任务 | 超期任务 |
|------|---------|---------|
| 认领 | → IN_PROGRESS | → **保持 OVERDUE**（不"洗白"） |
| 回填进展 | 正常记录 | 正常记录 |
| 进展 100% | → COMPLETED | → COMPLETED（`is_overdue=False`） |
| 办结 | → COMPLETED | → COMPLETED（`is_overdue=False`） |
| 退回 | → RETURNED | → RETURNED |

超期任务被办结时 `is_overdue` 会被清为 False，但统计模块在计算"逾期完成"时通过比较 `completed_at > deadline` 来判定，不依赖 `is_overdue` 字段。

---

## 五、退回与转办流转

### 5.1 退回（return_subtask，crud_task.py L283-341）

**谁可以退回**：子任务的认领人（`claimed_user_id`），且属于子任务的指派部门

**前置条件**：子任务状态为 `IN_PROGRESS` 或 `OVERDUE`

**退回后状态变化**：

| 字段 | 退回前 | 退回后 |
|------|-------|-------|
| `status` | IN_PROGRESS / OVERDUE | **RETURNED** |
| `claimed_user_id` | 认领人ID | **NULL** |
| `claimed_at` | 认领时间 | **NULL** |
| `return_reason` | — | 退回理由 |
| `transfer_count` | N | N+1 |

**伴随动作**：
1. 创建 `TaskTransfer` 记录（`transfer_type=RETURN`，`from_department_id` = 当前部门，`to_department_id` = 主任务发起方部门）
2. 创建 `TaskMessage` 通知发起方部门
3. 调用 `update_main_task_status()`

### 5.2 转办（reassign_subtask，crud_task.py L344-403）

**谁可以转办**：主任务的发起人（`initiator_id`）

**前置条件**：子任务状态为 `RETURNED`、`UNASSIGNED` 或 `ASSIGNED`

**转办后状态变化**：

| 字段 | 转办前 | 转办后 |
|------|-------|-------|
| `status` | RETURNED / UNASSIGNED / ASSIGNED | **ASSIGNED** |
| `assigned_department_id` | 原部门ID | **新目标部门ID** |
| `assigned_dept_type` | 原部门类型 | **新目标部门类型** |
| `claimed_user_id` | 可能有 | **NULL** |
| `claimed_at` | 可能有 | **NULL** |
| `return_reason` | 可能有 | **NULL** |
| `transfer_count` | N | N+1 |

**伴随动作**：
1. 创建 `TaskTransfer` 记录（`transfer_type=REASSIGN`，`from_department_id` = 原部门或发起方部门，`to_department_id` = 新目标部门）
2. 创建 `TaskMessage` 通知目标部门
3. 调用 `update_main_task_status()`

---

## 六、主任务与子任务的状态流转图

### 6.1 子任务状态流转

```mermaid
stateDiagram-v2
    [*] --> UNASSIGNED : 创建时未找到对应部门

    [*] --> ASSIGNED : 创建时找到对应部门

    UNASSIGNED --> IN_PROGRESS : 认领（claim）
    ASSIGNED --> IN_PROGRESS : 认领（claim）
    OVERDUE --> OVERDUE : 认领（保持超期状态不洗白）

    IN_PROGRESS --> COMPLETED : 办结 / 进展回填达100%
    OVERDUE --> COMPLETED : 办结 / 进展回填达100%

    IN_PROGRESS --> RETURNED : 退回（return）
    OVERDUE --> RETURNED : 退回（return）

    RETURNED --> ASSIGNED : 主办方转办（reassign）
    UNASSIGNED --> ASSIGNED : 主办方转办（reassign）
    ASSIGNED --> ASSIGNED : 主办方转办（reassign，重新指派到新部门）

    IN_PROGRESS --> OVERDUE : 超期检测（deadline过期且未完成）
    ASSIGNED --> OVERDUE : 超期检测（deadline过期且未完成）
    UNASSIGNED --> OVERDUE : 超期检测（deadline过期且未完成）

    COMPLETED --> [*]

    note right of OVERDUE : is_overdue=True\n前端据此标红
    note right of RETURNED : return_reason记录退回理由\ntransfer_count+1
    note right of COMPLETED : is_overdue清为False\ncompleted_at记录办结时间
```

### 6.2 主任务状态流转

```mermaid
stateDiagram-v2
    [*] --> PENDING : 创建主任务

    PENDING --> IN_PROGRESS : 任一子任务变为 ASSIGNED/IN_PROGRESS/OVERDUE\n（规则B：update_main_task_status）

    IN_PROGRESS --> COMPLETED : 全部子任务变为 COMPLETED\n（规则A：update_main_task_status）

    COMPLETED --> IN_PROGRESS : 任一子任务变为 RETURNED\n（规则C：防御性逻辑，正常流程不会触发）

    IN_PROGRESS --> CANCELLED : （枚举中定义但代码未实现主动取消逻辑）

    COMPLETED --> [*]
    CANCELLED --> [*]

    note right of PENDING : 初始状态，子任务刚创建尚未流转
    note right of IN_PROGRESS : 至少有一个子任务在流转中
    note right of COMPLETED : 所有子任务均已办结
```

---

## 七、跨部门数据流转图

```mermaid
flowchart TB
    subgraph 主办方["主办方（发起部门）"]
        A1["发起主任务<br/>POST /tasks"]
        A2["转办子任务<br/>POST /subtasks/{id}/reassign"]
        A3["确认办结主任务<br/>POST /tasks/{id}/complete"]
    end

    subgraph 协办方A["协办方 A（如：住建部门）"]
        B1["查看待认领子任务<br/>GET /tasks/subtasks?dept_type=housing"]
        B2["认领子任务<br/>POST /subtasks/{id}/claim"]
        B3["回填进展<br/>POST /subtasks/{id}/progress"]
        B4["办结子任务<br/>POST /subtasks/{id}/complete"]
        B5["退回子任务<br/>POST /subtasks/{id}/return"]
    end

    subgraph 协办方B["协办方 B（如：财政部门）"]
        C1["查看待认领子任务<br/>GET /tasks/subtasks?dept_type=finance"]
        C2["认领子任务"]
        C3["回填进展"]
        C4["办结子任务"]
        C5["退回子任务"]
    end

    subgraph 系统内部["系统内部逻辑（无 API 入口）"]
        S1["check_and_update_overdue()<br/>读时懒检测超期"]
        S2["update_main_task_status()<br/>写后自动推进主任务状态"]
    end

    subgraph 数据表["核心数据表"]
        T1["main_tasks"]
        T2["sub_tasks"]
        T3["task_progress"]
        T4["task_messages"]
        T5["task_transfers"]
    end

    A1 -->|"创建 MainTask + N 个 SubTask<br/>按 assigned_dept_type 绑定部门"| T1
    A1 --> T2

    B1 -->|"dept_type 过滤"| T2
    B2 -->|"status: UNASSIGNED/ASSIGNED → IN_PROGRESS"| T2
    B2 -->|"触发"| S2
    B3 -->|"写入 TaskProgress"| T3
    B3 -->|"progress≥100 时自动 COMPLETED"| T2
    B3 -->|"触发"| S2
    B4 -->|"status → COMPLETED + final_opinion"| T2
    B4 -->|"触发"| S2
    B5 -->|"status → RETURNED + 通知主办方"| T2
    B5 --> T5
    B5 --> T4
    B5 -->|"触发"| S2

    A2 -->|"RETURNED/UNASSIGNED → ASSIGNED"| T2
    A2 --> T5
    A2 --> T4
    A2 -->|"触发"| S2

    S2 -->|"聚合子任务状态<br/>推进主任务 PENDING→IN_PROGRESS→COMPLETED"| T1
    S1 -->|"deadline过期 → OVERDUE + is_overdue=True"| T2

    A3 -->|"确认（需全部子任务 COMPLETED）"| T1

    T4 -->|"部门间留言<br/>sender → receiver_dept"| B1
    T4 --> C1
```

---

## 八、各模块协作说明

### 8.1 请求处理链路

```
Client → Router (参数校验/HTTP异常) → CRUD (业务逻辑/乐观锁) → task_utils (状态推进/超期检测) → DB
```

1. **Router 层**（`routers/tasks.py`）：负责参数校验、用户存在性检查、HTTP 状态码映射。不包含业务逻辑。
2. **CRUD 层**（`crud/crud_task.py`）：核心业务逻辑。所有写操作都在这里执行，使用 SQLAlchemy 的带条件 UPDATE 做乐观并发控制。
3. **Utils 层**（`utils/task_utils.py`）：两个纯函数，被 CRUD 层调用。`check_and_update_overdue()` 在读操作前刷新超期状态，`update_main_task_status()` 在写操作后推进主任务状态。

### 8.2 状态一致性保障

**子任务状态变更的原子性**：认领、办结、退回、转办四个写操作都使用 `UPDATE ... WHERE status IN (...) AND claimed_user_id = ...` 的模式，确保：
- 并发认领不会冲突
- 状态前置条件不满足时 rowcount=0，操作回滚

**主任务状态由子任务聚合驱动**：`update_main_task_status()` 每次都重新查询所有子任务的当前状态做聚合判定，不依赖中间变量或缓存，保证最终一致性。

**超期检测是读时修复**：不做定时轮询，靠每次读操作时调用 `check_and_update_overdue()` 来"追赶"超期状态。这意味着超期标记的延迟取决于该子任务多久被访问一次。

### 8.3 跨部门通信机制

系统提供了两种跨部门信息传递方式：

1. **结构化流转**（退回/转办）：通过 `TaskTransfer` 记录和 `TaskMessage` 通知实现。退回时通知发起方，转办时通知目标方。`transfer_count` 字段记录流转次数。
2. **非结构化留言**（`TaskMessage`）：协办方之间可以发送留言，`receiver_dept_id` 指向目标部门，`is_read` 标记已读状态。留言可以关联到具体子任务（`sub_task_id` 可选）。

### 8.4 统计模块的协作

统计模块（`crud/crud_statistics.py`）在每次查询前也会调用 `check_and_update_overdue()`，确保统计数据的时效性。部门统计特别处理了转办场景：通过分析 `TaskTransfer` 记录，将转办后的子任务归入最终承接部门，避免重复计数。

---

## 九、关键枚举速查

### MainTaskStatus

| 值 | 含义 | 进入条件 |
|----|------|---------|
| `pending` | 待流转 | 创建时初始状态 |
| `in_progress` | 进行中 | 任意子任务开始流转（ASSIGNED/IN_PROGRESS/OVERDUE） |
| `completed` | 已办结 | 全部子任务 COMPLETED |
| `cancelled` | 已取消 | 枚举定义存在，代码未实现主动取消 |

### SubTaskStatus

| 值 | 含义 | 进入条件 | 可流转到 |
|----|------|---------|---------|
| `unassigned` | 待指派 | 创建时未找到对应部门 | IN_PROGRESS(认领), OVERDUE(超期), ASSIGNED(转办) |
| `assigned` | 已指派 | 创建时找到对应部门 / 转办后 | IN_PROGRESS(认领), OVERDUE(超期), ASSIGNED(再次转办) |
| `in_progress` | 进行中 | 认领后 | COMPLETED(办结), RETURNED(退回), OVERDUE(超期) |
| `completed` | 已办结 | 办结/进展100% | 终态 |
| `overdue` | 已超期 | deadline 过期且未完成 | COMPLETED(办结), RETURNED(退回), OVERDUE(认领保持) |
| `returned` | 已退回 | 认领人退回 | ASSIGNED(转办) |

### DepartmentType

| 值 | 对应部门 |
|----|---------|
| `traffic_police` | 交管部门 |
| `housing` | 住建部门 |
| `finance` | 财政部门 |

### TaskType

| 值 | 含义 |
|----|------|
| `zebra_crossing` | 斑马线改造 |
| `road_maintenance` | 道路维护 |
| `traffic_facility` | 交通设施 |
| `other` | 其他 |
