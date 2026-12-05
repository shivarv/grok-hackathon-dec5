import { useCallback, useEffect, useState } from "react";
import { tasksApi } from "../../api/tasksApi.js";

/** Loads tasks for a filter and exposes CRUD actions that keep the list in sync. */
export function useTasks(filter) {
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setTasks(await tasksApi.list({ completed: filter }));
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    load();
  }, [load]);

  const createTask = async (data) => {
    await tasksApi.create(data);
    await load();
  };

  const toggleTask = async (task) => {
    await tasksApi.update(task.id, { completed: !task.completed });
    await load();
  };

  const deleteTask = async (id) => {
    await tasksApi.remove(id);
    setTasks((prev) => prev.filter((t) => t.id !== id));
  };

  return { tasks, loading, error, reload: load, createTask, toggleTask, deleteTask };
}
