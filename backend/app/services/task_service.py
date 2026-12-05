from collections.abc import Sequence

from app.dao.task_dao import TaskDAO
from app.models.task import Task
from app.schemas.task import TaskCreate, TaskUpdate


class TaskNotFoundError(Exception):
    def __init__(self, task_id: int) -> None:
        super().__init__(f"Task {task_id} not found")
        self.task_id = task_id


class TaskService:
    """Business logic for tasks. Talks to the database only through TaskDAO."""

    def __init__(self, dao: TaskDAO) -> None:
        self.dao = dao

    def list_tasks(self, completed: bool | None = None, offset: int = 0, limit: int = 100) -> Sequence[Task]:
        if completed is None:
            return self.dao.list(offset=offset, limit=limit)
        return self.dao.list_by_status(completed, offset=offset, limit=limit)

    def get_task(self, task_id: int) -> Task:
        task = self.dao.get(task_id)
        if task is None:
            raise TaskNotFoundError(task_id)
        return task

    def create_task(self, payload: TaskCreate) -> Task:
        return self.dao.create(payload.model_dump())

    def update_task(self, task_id: int, payload: TaskUpdate) -> Task:
        task = self.get_task(task_id)
        return self.dao.update(task, payload.model_dump(exclude_unset=True))

    def delete_task(self, task_id: int) -> None:
        self.dao.delete(self.get_task(task_id))
