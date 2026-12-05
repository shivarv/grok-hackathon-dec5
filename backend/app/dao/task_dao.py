from collections.abc import Sequence

from sqlalchemy import select

from app.dao.base_dao import BaseDAO
from app.models.task import Task


class TaskDAO(BaseDAO[Task]):
    model = Task

    def list(self, *, offset: int = 0, limit: int = 100) -> Sequence[Task]:
        stmt = select(Task).order_by(Task.created_at.desc()).offset(offset).limit(limit)
        return self.session.scalars(stmt).all()

    def list_by_status(self, completed: bool, *, offset: int = 0, limit: int = 100) -> Sequence[Task]:
        stmt = (
            select(Task)
            .where(Task.completed.is_(completed))
            .order_by(Task.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return self.session.scalars(stmt).all()
