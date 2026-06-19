from datetime import datetime, timedelta
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import SessionLocal, Base, engine
from app.models.models import (
    Department, DepartmentType, User, MainTask, SubTask,
    MainTaskStatus, SubTaskStatus, TaskType, TaskProgress, TaskMessage,
    TaskTransfer, TransferType
)


def init_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        print("=" * 60)
        print("正在初始化多部门联动处置系统数据库...")
        print("=" * 60)

        depts_data = [
            {"name": "市交通管理局", "code": "JTJ001", "type": DepartmentType.TRAFFIC_POLICE,
             "description": "负责交通秩序管理、交通设施规划"},
            {"name": "市住房和城乡建设局", "code": "ZJJ001", "type": DepartmentType.HOUSING,
             "description": "负责道路建设、改造及施工质量监督"},
            {"name": "市财政局", "code": "CZJ001", "type": DepartmentType.FINANCE,
             "description": "负责专项经费预算审核与资金拨付"}
        ]
        departments = []
        for d in depts_data:
            dept = Department(**d)
            db.add(dept)
            departments.append(dept)
        db.flush()
        print(f"  ✓ 已创建 {len(departments)} 个部门")

        dept_map = {d.type.value: d for d in departments}

        users_data = [
            {"username": "jg_zhang", "name": "张警官", "department_id": dept_map["traffic_police"].id},
            {"username": "jg_li", "name": "李警官", "department_id": dept_map["traffic_police"].id},
            {"username": "zj_wang", "name": "王工", "department_id": dept_map["housing"].id},
            {"username": "zj_chen", "name": "陈工程师", "department_id": dept_map["housing"].id},
            {"username": "cz_liu", "name": "刘科长", "department_id": dept_map["finance"].id},
            {"username": "cz_zhao", "name": "赵会计", "department_id": dept_map["finance"].id},
        ]
        users = []
        for u in users_data:
            user = User(**u)
            db.add(user)
            users.append(user)
        db.flush()
        print(f"  ✓ 已创建 {len(users)} 个用户")

        user_map = {}
        for u in users:
            if u.username.startswith("jg_") and "jg" not in user_map:
                user_map["jg"] = u
            if u.username.startswith("zj_") and "zj" not in user_map:
                user_map["zj"] = u
            if u.username.startswith("cz_") and "cz" not in user_map:
                user_map["cz"] = u

        now = datetime.utcnow()

        task1 = MainTask(
            title="人民大道3处斑马线防滑改造工程",
            description="人民大道东段K2+300、K3+500、K4+800三处斑马线年久失修，雨天湿滑事故频发。需联合住建缩短斑马线并铺设防滑材料，财政局落实专项经费。",
            task_type=TaskType.ZEBRA_CROSSING,
            location="人民大道东段K2+300至K4+800段",
            initiator_id=user_map["jg"].id,
            initiator_dept_id=dept_map["traffic_police"].id,
            status=MainTaskStatus.IN_PROGRESS,
            deadline=now + timedelta(days=30),
            created_at=now - timedelta(days=3)
        )
        db.add(task1)
        db.flush()

        st1_1 = SubTask(
            main_task_id=task1.id,
            title="现场勘查与施工方案设计",
            description="对三处斑马线进行现场测量，确定缩短后的斑马线长度、防滑材料选型，出具施工设计图纸。",
            assigned_dept_type=DepartmentType.HOUSING,
            assigned_department_id=dept_map["housing"].id,
            claimed_user_id=user_map["zj"].id,
            deadline=now + timedelta(days=7),
            status=SubTaskStatus.IN_PROGRESS,
            claimed_at=now - timedelta(days=2),
            created_at=now - timedelta(days=3)
        )
        st1_2 = SubTask(
            main_task_id=task1.id,
            title="专项经费审核与拨付",
            description="审核斑马线改造工程预算约58万元，办理专项经费拨付手续。",
            assigned_dept_type=DepartmentType.FINANCE,
            assigned_department_id=dept_map["finance"].id,
            claimed_user_id=user_map["cz"].id,
            deadline=now + timedelta(days=10),
            status=SubTaskStatus.IN_PROGRESS,
            claimed_at=now - timedelta(days=1),
            created_at=now - timedelta(days=3)
        )
        st1_3 = SubTask(
            main_task_id=task1.id,
            title="施工期间交通组织与安全防护",
            description="制定施工期间的交通分流方案，设置警示标志，安排警力保障施工路段交通安全。",
            assigned_dept_type=DepartmentType.TRAFFIC_POLICE,
            assigned_department_id=dept_map["traffic_police"].id,
            deadline=now + timedelta(days=25),
            status=SubTaskStatus.ASSIGNED,
            created_at=now - timedelta(days=3)
        )
        db.add_all([st1_1, st1_2, st1_3])
        db.flush()

        db.add_all([
            TaskProgress(
                sub_task_id=st1_1.id,
                operator_id=user_map["zj"].id,
                progress_percent=30,
                content="已完成K2+300和K3+500两处现场测量，绘制初步平面图。K4+800段因地下管线复杂，待与管线单位确认后复测。",
                created_at=now - timedelta(days=1)
            ),
            TaskProgress(
                sub_task_id=st1_2.id,
                operator_id=user_map["cz"].id,
                progress_percent=40,
                content="已收悉住建部门提交的58万元预算报告，正联合第三方机构进行造价审核。",
                created_at=now - timedelta(hours=6)
            )
        ])

        task2 = MainTask(
            title="解放北路5处路口交通设施升级",
            description="解放北路5个主要路口信号灯老化、标线模糊，需交管升级信号灯系统，住建重新施划热熔标线，财政安排年度维护经费。",
            task_type=TaskType.TRAFFIC_FACILITY,
            location="解放北路与人民路、建设路、和平路、中山路、胜利路交叉口",
            initiator_id=user_map["jg"].id,
            initiator_dept_id=dept_map["traffic_police"].id,
            status=MainTaskStatus.PENDING,
            deadline=now + timedelta(days=45),
            created_at=now - timedelta(hours=5)
        )
        db.add(task2)
        db.flush()

        st2_1 = SubTask(
            main_task_id=task2.id,
            title="信号灯系统升级采购与安装",
            description="采购5套智能交通信号控制机及配套LED信号灯，完成安装调试。",
            assigned_dept_type=DepartmentType.TRAFFIC_POLICE,
            assigned_department_id=dept_map["traffic_police"].id,
            deadline=now + timedelta(days=30),
            status=SubTaskStatus.ASSIGNED,
            created_at=now - timedelta(hours=5)
        )
        st2_2 = SubTask(
            main_task_id=task2.id,
            title="路口热熔标线施划",
            description="清除旧标线，重新施划5个路口的车道分界线、停止线、人行横道线等，约1200平方米。",
            assigned_dept_type=DepartmentType.HOUSING,
            assigned_department_id=dept_map["housing"].id,
            deadline=now + timedelta(days=20),
            status=SubTaskStatus.UNASSIGNED,
            created_at=now - timedelta(hours=5)
        )
        st2_3 = SubTask(
            main_task_id=task2.id,
            title="年度交通设施维护经费调整",
            description="在年度交通维护预算中追加设施升级经费约32万元。",
            assigned_dept_type=DepartmentType.FINANCE,
            assigned_department_id=dept_map["finance"].id,
            deadline=now + timedelta(days=15),
            status=SubTaskStatus.UNASSIGNED,
            created_at=now - timedelta(hours=5)
        )
        db.add_all([st2_1, st2_2, st2_2, st2_3])
        db.flush()

        task3 = MainTask(
            title="滨江大道道路路面维修工程",
            description="滨江大道南段约2.3公里路面出现多处坑洞、龟裂，需住建实施路面修补，交管施工期间交通管制，财政拨付维修款。已全部完工办结。",
            task_type=TaskType.ROAD_MAINTENANCE,
            location="滨江大道南段K0+000至K2+300",
            initiator_id=user_map["jg"].id,
            initiator_dept_id=dept_map["traffic_police"].id,
            status=MainTaskStatus.COMPLETED,
            deadline=now - timedelta(days=15),
            created_at=now - timedelta(days=60),
            completed_at=now - timedelta(days=20)
        )
        db.add(task3)
        db.flush()

        st3_1 = SubTask(
            main_task_id=task3.id,
            title="路面病害排查与维修施工",
            description="完成2.3公里路面坑洞修补、龟裂处理和沥青罩面。",
            assigned_dept_type=DepartmentType.HOUSING,
            assigned_department_id=dept_map["housing"].id,
            claimed_user_id=user_map["zj"].id,
            deadline=now - timedelta(days=25),
            status=SubTaskStatus.COMPLETED,
            claimed_at=now - timedelta(days=58),
            completed_at=now - timedelta(days=30),
            final_opinion="沥青混凝土罩面35mm厚，修补坑洞128处，总面积约9800㎡，经检测平整度、压实度均符合规范要求。"
        )
        st3_2 = SubTask(
            main_task_id=task3.id,
            title="施工期间交通管制与分流",
            description="施工期间实施半幅通行，安排专人疏导，夜间全封闭作业。",
            assigned_dept_type=DepartmentType.TRAFFIC_POLICE,
            assigned_department_id=dept_map["traffic_police"].id,
            claimed_user_id=user_map["jg"].id,
            deadline=now - timedelta(days=22),
            status=SubTaskStatus.COMPLETED,
            claimed_at=now - timedelta(days=55),
            completed_at=now - timedelta(days=25),
            final_opinion="施工期间未发生大面积拥堵和安全事故，交通组织方案执行良好。"
        )
        st3_3 = SubTask(
            main_task_id=task3.id,
            title="维修经费拨付",
            description="拨付滨江大道维修工程款126万元。",
            assigned_dept_type=DepartmentType.FINANCE,
            assigned_department_id=dept_map["finance"].id,
            claimed_user_id=user_map["cz"].id,
            deadline=now - timedelta(days=40),
            status=SubTaskStatus.COMPLETED,
            claimed_at=now - timedelta(days=58),
            completed_at=now - timedelta(days=45),
            final_opinion="预算审核无误，已通过国库集中支付拨付至施工单位账户，相关凭证已归档。"
        )
        db.add_all([st3_1, st3_2, st3_3])
        db.flush()

        db.add(TaskMessage(
            main_task_id=task1.id,
            sub_task_id=st1_1.id,
            sender_id=user_map["zj"].id,
            receiver_dept_id=dept_map["finance"].id,
            content="请财政局加快预算审核，我们现场勘查中发现K4+800段地下有燃气管道，防滑材料铺设工艺需调整，预算可能增加约3万元，下周会提交补充说明。",
            created_at=now - timedelta(hours=12)
        ))
        db.add(TaskMessage(
            main_task_id=task1.id,
            sender_id=user_map["cz"].id,
            receiver_dept_id=dept_map["housing"].id,
            content="收到，我们会预留调整空间。请住建部门务必在本周内提交正式的补充预算文件，以便走审批流程。",
            created_at=now - timedelta(hours=8)
        ))
        db.add(TaskMessage(
            main_task_id=task1.id,
            sender_id=user_map["jg"].id,
            receiver_dept_id=dept_map["housing"].id,
            content="交管这边已准备好施工期间交通方案初稿，等住建确定具体施工时间段后可随时对接。",
            created_at=now - timedelta(hours=2)
        ))

        task4 = MainTask(
            title="环城路紧急坑槽修补（超期任务）",
            description="环城路K5+200处出现大面积坑槽，需立即修补。此任务已超期，用于演示超期标红催办功能。",
            task_type=TaskType.ROAD_MAINTENANCE,
            location="环城路K5+200",
            initiator_id=user_map["jg"].id,
            initiator_dept_id=dept_map["traffic_police"].id,
            status=MainTaskStatus.IN_PROGRESS,
            deadline=now - timedelta(days=2),
            created_at=now - timedelta(days=12)
        )
        db.add(task4)
        db.flush()

        st4_1 = SubTask(
            main_task_id=task4.id,
            title="坑槽应急修补",
            description="紧急处理坑槽，确保行车安全。",
            assigned_dept_type=DepartmentType.HOUSING,
            assigned_department_id=dept_map["housing"].id,
            claimed_user_id=user_map["zj"].id,
            deadline=now - timedelta(days=3),
            status=SubTaskStatus.OVERDUE,
            is_overdue=True,
            claimed_at=now - timedelta(days=11),
            created_at=now - timedelta(days=12)
        )
        st4_2 = SubTask(
            main_task_id=task4.id,
            title="应急经费审批",
            description="拨付应急抢修款8万元。",
            assigned_dept_type=DepartmentType.FINANCE,
            assigned_department_id=dept_map["finance"].id,
            claimed_user_id=user_map["cz"].id,
            deadline=now - timedelta(days=5),
            status=SubTaskStatus.COMPLETED,
            is_overdue=False,
            claimed_at=now - timedelta(days=11),
            completed_at=now - timedelta(days=8),
            final_opinion="应急抢修款已加急拨付。"
        )
        db.add_all([st4_1, st4_2])

        task5 = MainTask(
            title="老旧小区周边道路设施综合整治",
            description="多个老旧小区周边道路设施破损严重，需多部门联合整治。包含已转办演示场景。",
            task_type=TaskType.OTHER,
            location="城东区各老旧小区周边",
            initiator_id=user_map["jg"].id,
            initiator_dept_id=dept_map["traffic_police"].id,
            status=MainTaskStatus.IN_PROGRESS,
            deadline=now + timedelta(days=60),
            created_at=now - timedelta(days=5)
        )
        db.add(task5)
        db.flush()

        st5_1 = SubTask(
            main_task_id=task5.id,
            title="人行道破损修复",
            description="修复各小区周边破损人行道约800平方米。",
            assigned_dept_type=DepartmentType.HOUSING,
            assigned_department_id=dept_map["housing"].id,
            deadline=now + timedelta(days=40),
            status=SubTaskStatus.IN_PROGRESS,
            claimed_user_id=user_map["zj"].id,
            claimed_at=now - timedelta(days=3),
            created_at=now - timedelta(days=5),
            transfer_count=0
        )
        st5_2 = SubTask(
            main_task_id=task5.id,
            title="小区出入口交通标识完善",
            description="在各小区出入口增设警示标志、减速带等交通设施。",
            assigned_dept_type=DepartmentType.TRAFFIC_POLICE,
            assigned_department_id=dept_map["traffic_police"].id,
            deadline=now + timedelta(days=30),
            status=SubTaskStatus.RETURNED,
            return_reason="此事应由住建部门负责，交通设施安装属住建部门职责范围。经核实，该小区出入口减速带为人行道附属设施，建议转住建部门办理。",
            created_at=now - timedelta(days=5),
            transfer_count=2,
            claimed_user_id=None,
            claimed_at=None
        )
        st5_3 = SubTask(
            main_task_id=task5.id,
            title="整治经费保障",
            description="落实综合整治专项经费约80万元。",
            assigned_dept_type=DepartmentType.FINANCE,
            assigned_department_id=dept_map["finance"].id,
            deadline=now + timedelta(days=20),
            status=SubTaskStatus.ASSIGNED,
            created_at=now - timedelta(days=5),
            transfer_count=0
        )
        db.add_all([st5_1, st5_2, st5_3])
        db.flush()

        db.add_all([
            TaskTransfer(
                sub_task_id=st5_2.id,
                main_task_id=task5.id,
                transfer_type=TransferType.REASSIGN,
                from_department_id=dept_map["finance"].id,
                to_department_id=dept_map["traffic_police"].id,
                operator_id=user_map["jg"].id,
                reason="初步误判为经费问题，实际为交通设施安装任务，重新指派交管部门。",
                created_at=now - timedelta(days=4)
            ),
            TaskTransfer(
                sub_task_id=st5_2.id,
                main_task_id=task5.id,
                transfer_type=TransferType.RETURN,
                from_department_id=dept_map["traffic_police"].id,
                to_department_id=dept_map["traffic_police"].id,
                operator_id=user_map["jg"].id,
                reason="此事应由住建部门负责，交通设施安装属住建部门职责范围。经核实，该小区出入口减速带为人行道附属设施，建议转住建部门办理。",
                created_at=now - timedelta(days=1)
            )
        ])

        db.add(TaskMessage(
            main_task_id=task5.id,
            sub_task_id=st5_2.id,
            sender_id=user_map["jg"].id,
            receiver_dept_id=dept_map["traffic_police"].id,
            content="子任务「小区出入口交通标识完善」已退回主办方，退回理由：此事应由住建部门负责，交通设施安装属住建部门职责范围。经核实，该小区出入口减速带为人行道附属设施，建议转住建部门办理。",
            created_at=now - timedelta(days=1)
        ))

        db.add(TaskProgress(
            sub_task_id=st5_1.id,
            operator_id=user_map["zj"].id,
            progress_percent=25,
            content="已完成3个小区的人行道破损排查，正在制定修复方案。",
            created_at=now - timedelta(days=2)
        ))

        db.commit()

        total_main = db.query(MainTask).count()
        total_sub = db.query(SubTask).count()
        total_msg = db.query(TaskMessage).count()
        total_prog = db.query(TaskProgress).count()
        total_transfers = db.query(TaskTransfer).count()

        print("=" * 60)
        print("数据库初始化完成！")
        print(f"  部门: {len(departments)} 个")
        print(f"  用户: {len(users)} 个")
        print(f"  主任务: {total_main} 件（其中进行中 {db.query(MainTask).filter(MainTask.status.in_([MainTaskStatus.PENDING, MainTaskStatus.IN_PROGRESS])).count()} 件）")
        print(f"  协办子任务: {total_sub} 件")
        print(f"  进展记录: {total_prog} 条")
        print(f"  部门间留言: {total_msg} 条")
        print(f"  转办记录: {total_transfers} 条")
        print("=" * 60)
        print("\n可登录用户：")
        print(f"  交管：张警官 (jg_zhang) / 李警官 (jg_li)")
        print(f"  住建：王工 (zj_wang) / 陈工程师 (zj_chen)")
        print(f"  财政：刘科长 (cz_liu) / 赵会计 (cz_zhao)")
        print("\n演示任务说明：")
        print("  1. 【进行中】人民大道3处斑马线防滑改造 — 含3条子任务、2条进展、3条留言")
        print("  2. 【待流转】解放北路5处路口交通设施升级 — 含3条子任务（部分待认领）")
        print("  3. 【已办结】滨江大道道路路面维修工程 — 含3条已办结子任务（用于统计）")
        print("  4. 【超期催办】环城路紧急坑槽修补 — 含1条超期标红子任务")
        print("  5. 【转办演示】老旧小区周边道路设施综合整治 — 含退回转办场景、2条转办记录")
        print("\n新增功能接口：")
        print("  - 协办方退回：POST /tasks/subtasks/{subtask_id}/return")
        print("  - 主办方转办：POST /tasks/subtasks/{subtask_id}/reassign")
        print("  - 流转轨迹：GET /tasks/subtasks/{subtask_id}/transfers")
        print("  - 进度看板：GET /tasks/{task_id}/progress-board")
        print("\n启动服务命令：uvicorn app.main:app --reload --port 8000")
        print("API文档地址：http://localhost:8000/docs")
        print("=" * 60)

    except Exception as e:
        db.rollback()
        print(f"初始化失败: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    init_database()
