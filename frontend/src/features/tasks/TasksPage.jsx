import { useState } from "react";
import { PageHeader } from "../../components/layout";
import { Card, CardHeader, Tabs } from "../../components/ui";
import TaskForm from "./TaskForm.jsx";
import TaskList from "./TaskList.jsx";
import { useTasks } from "./useTasks.js";

const FILTERS = [
  { value: null, label: "All" },
  { value: false, label: "Open" },
  { value: true, label: "Done" },
];

export default function TasksPage() {
  const [filter, setFilter] = useState(null);
  const { tasks, loading, error, reload, createTask, toggleTask, deleteTask } = useTasks(filter);

  return (
    <>
      <PageHeader title="Tasks" description="React + Tailwind frontend talking to a FastAPI + Postgres backend." />
      <div className="grid gap-6 lg:grid-cols-[1fr_1.5fr]">
        <div>
          <TaskForm onSubmit={createTask} />
        </div>
        <Card>
          <CardHeader
            title="Your tasks"
            action={<Tabs options={FILTERS} value={filter} onChange={setFilter} />}
          />
          <TaskList
            tasks={tasks}
            loading={loading}
            error={error}
            onRetry={reload}
            onToggle={toggleTask}
            onDelete={deleteTask}
          />
        </Card>
      </div>
    </>
  );
}
