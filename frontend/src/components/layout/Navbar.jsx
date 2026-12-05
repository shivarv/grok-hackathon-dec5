import Icon from "../ui/Icon.jsx";
import Container from "./Container.jsx";

export default function Navbar() {
  return (
    <header className="bg-hero relative overflow-hidden text-white">
      <Container className="flex h-20 items-center justify-between">
        <div className="flex items-center gap-3">
          <span className="bg-brand flex h-11 w-11 items-center justify-center rounded-xl shadow-glow ring-1 ring-white/20">
            <Icon name="bridge" className="h-6 w-6" />
          </span>
          <div>
            <p className="text-lg font-extrabold tracking-[0.18em]">
              TIPPING POINT <span className="text-gradient">AI</span>
            </p>
            <p className="text-xs text-indigo-100/70">Predict Risk · Quantify Delay · Defend Investment</p>
          </div>
        </div>
        <div className="hidden items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1.5 text-xs text-indigo-100/80 backdrop-blur sm:flex">
          <Icon name="shield" className="h-3.5 w-3.5" />
          Decision support · not an official MassDOT assessment
        </div>
      </Container>
    </header>
  );
}
