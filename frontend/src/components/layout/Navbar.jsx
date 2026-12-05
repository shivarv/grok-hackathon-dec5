import Container from "./Container.jsx";

export default function Navbar() {
  return (
    <header className="border-b border-border bg-surface">
      <Container className="flex h-16 items-center justify-between">
        <div>
          <p className="text-lg font-extrabold tracking-[0.2em] text-foreground">TIPPING POINT</p>
          <p className="text-xs text-muted">Massachusetts Infrastructure Investment Intelligence</p>
        </div>
        <span className="hidden text-xs text-muted sm:block">Decision support · not an official MassDOT assessment</span>
      </Container>
    </header>
  );
}
