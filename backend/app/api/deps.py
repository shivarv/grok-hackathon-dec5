from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.dao.task_dao import TaskDAO
from app.db.session import get_db
from app.services.task_service import TaskService

DbSession = Annotated[Session, Depends(get_db)]


def get_task_service(db: DbSession) -> TaskService:
    return TaskService(TaskDAO(db))


TaskServiceDep = Annotated[TaskService, Depends(get_task_service)]
