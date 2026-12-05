import AppLayout from "./components/layout/AppLayout.jsx";
import TasksPage from "./features/tasks/TasksPage.jsx";

export default function App() {
  return (
    <AppLayout>
      <TasksPage />
    </AppLayout>
  );
}
