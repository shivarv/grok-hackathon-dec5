import Container from "./Container.jsx";

export default function Navbar() {
  return (
    <header className="border-b border-border bg-surface">
      <Container className="flex h-14 items-center justify-between">
        <span className="text-base font-semibold text-foreground">Grok Hackathon</span>
      </Container>
    </header>
  );
}
