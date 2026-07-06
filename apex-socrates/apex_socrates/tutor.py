"""苏格拉底引导导师核心。

把错误识别、动态脚手架、提示生成、对话状态机与认知锚定串成对外接口。能从数据库
按题目 id 开启会话，也能直接对一个 :class:`Problem` 进行引导。
"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_deepseek import DeepSeekClient, Problem
from apex_logger import get_logger

from .dialog_manager import DialogManager
from .models import DialogSession, TutorResponse

_logger = get_logger("apex.socrates")


class SocraticTutor:
    """动态脚手架引导导师（对外主入口）。"""

    def __init__(
        self,
        db: Database | None = None,
        *,
        client: DeepSeekClient | None = None,
    ) -> None:
        """
        Args:
            db: 数据库（按题 id 开启会话、卡壳入库用）；可为 None。
            client: 可选 DeepSeek 客户端；无则全程本地兜底。
        """
        self.db = db
        self._manager = DialogManager(db, client=client)

    def begin(
        self,
        problem: Problem,
        *,
        question_id: int | None = None,
        standard_solution: str = "",
        max_rounds: int = 5,
    ) -> DialogSession:
        """对一个题目对象开启引导会话。"""
        return self._manager.start(
            problem,
            question_id=question_id,
            standard_solution=standard_solution,
            max_rounds=max_rounds,
        )

    def begin_from_question(self, question_id: int, *, max_rounds: int = 5) -> DialogSession:
        """从数据库按题目 id 开启引导会话。

        Args:
            question_id: 题目 id。
            max_rounds: 引导轮数上限。

        Returns:
            :class:`DialogSession`。

        Raises:
            RecordNotFoundError: 题目不存在。
            SocratesError: 未配置数据库。
        """
        if self.db is None:
            from .exceptions import SessionNotStartedError

            raise SessionNotStartedError(
                "未配置数据库，无法按 id 开启会话。修复建议：构造 SocraticTutor 时传入 db，"
                "或改用 begin(problem)。"
            )
        q = questions_crud.require(self.db, question_id)
        knowledge_points = [kp for kp in (q.category, q.sub_category) if kp]
        problem = Problem(
            content=q.content,
            answer=q.answer,
            knowledge_points=knowledge_points,
            difficulty=q.difficulty,
            category=q.category,
        )
        return self._manager.start(
            problem, question_id=question_id, standard_solution=q.answer, max_rounds=max_rounds
        )

    def respond(
        self,
        session: DialogSession,
        user_answer: str,
        user_steps: list[str] | None = None,
    ) -> TutorResponse:
        """处理一次用户作答，返回导师回应（引导/表扬/兜底）。"""
        return self._manager.submit(session, user_answer, user_steps)

    @staticmethod
    def is_stuck_question(db: Database, question_id: int) -> bool:
        """该题是否被标记为卡壳题（优先复习）。"""
        return DialogManager.is_stuck_question(db, question_id)
