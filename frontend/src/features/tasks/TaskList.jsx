import { Alert, Button, EmptyState, Spinner } from "../../components/ui";
import TaskItem from "./TaskItem.jsx";

export default function TaskList({ tasks, loading, error, onRetry, onToggle, onDelete }) {
  if (loading) {
    return (
      <div className="flex justify-center py-12 text-primary">
        <Spinner />
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-6">
        <Alert variant="danger" title="Could not load tasks">
          <p>{error}</p>
          <Button variant="secondary" size="sm" className="mt-3" onClick={onRetry}>
            Try again
          </Button>
        </Alert>
      </div>
    );
  }

  if (tasks.length === 0) {
    return <EmptyState title="No tasks here" description="Create a task to get started." />;
  }

  return (
    <ul className="divide-y divide-border">
      {tasks.map((task) => (
        <TaskItem key={task.id} task={task} onToggle={onToggle} onDelete={onDelete} />
      ))}
    </ul>
  );
}
