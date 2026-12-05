import { Badge, Button, Checkbox } from "../../components/ui";
import { cn } from "../../lib/cn.js";

export default function TaskItem({ task, onToggle, onDelete }) {
  return (
    <li className="flex items-start gap-3 px-6 py-4">
      <Checkbox
        className="mt-1"
        checked={task.completed}
        onChange={() => onToggle(task)}
        aria-label={`Mark "${task.title}" as ${task.completed ? "incomplete" : "complete"}`}
      />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <p className={cn("truncate text-sm font-medium", task.completed && "text-muted line-through")}>
            {task.title}
          </p>
          <Badge variant={task.completed ? "success" : "primary"}>
            {task.completed ? "Done" : "Open"}
          </Badge>
        </div>
        {task.description && <p className="mt-1 text-sm text-muted">{task.description}</p>}
      </div>
      <Button variant="ghost" size="sm" onClick={() => onDelete(task.id)}>
        Delete
      </Button>
    </li>
  );
}
