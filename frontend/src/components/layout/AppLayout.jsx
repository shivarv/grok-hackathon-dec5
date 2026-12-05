import Container from "./Container.jsx";
import Navbar from "./Navbar.jsx";

export default function AppLayout({ children }) {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1 py-8">
        <Container>{children}</Container>
      </main>
    </div>
  );
}
