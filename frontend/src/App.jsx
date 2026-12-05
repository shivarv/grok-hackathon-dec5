import AppLayout from "./components/layout/AppLayout.jsx";
import HelloPage from "./features/hello/HelloPage.jsx";

// Swap HelloPage for TasksPage (features/tasks/TasksPage.jsx) once the API is deployed.
export default function App() {
  return (
    <AppLayout>
      <HelloPage />
    </AppLayout>
  );
}
