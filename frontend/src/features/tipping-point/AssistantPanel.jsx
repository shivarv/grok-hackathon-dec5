import { useEffect, useRef, useState } from "react";
import { tpApi } from "../../api/tippingPointApi.js";
import { Button, Card, CardBody, CardHeader, Icon, Spinner } from "../../components/ui";
import { cn } from "../../lib/cn.js";
import { MockNotice } from "./shared.jsx";

const EXAMPLES = [
  "Which bridges should we invest in with $2 million?",
  "Reduce the budget by 30%.",
  "Why should we prioritize this bridge?",
  "Generate a funding justification for the recommended projects.",
];

/** Chat UI. The backend forwards to Person 1's run_agent(user_message). */
export default function AssistantPanel() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [isMock, setIsMock] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages, busy]);

  const send = async (text) => {
    const message = text.trim();
    if (!message || busy) return;
    const history = messages.filter((m) => !m.error).map(({ role, content }) => ({ role, content }));
    setMessages((m) => [...m, { role: "user", content: message }]);
    setInput("");
    setBusy(true);
    try {
      const res = await tpApi.chat(message, history);
      setIsMock(res.is_mock);
      setMessages((m) => [...m, { role: "assistant", content: res.reply }]);
    } catch (e) {
      setMessages((m) => [...m, { role: "assistant", content: `Error: ${e.message}`, error: true }]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card className="flex h-full flex-col">
      <CardHeader
        title="Grok Investment Assistant"
        description="Ask about bridge investments"
        action={
          <span className="bg-brand flex h-9 w-9 items-center justify-center rounded-xl text-white shadow-glow">
            <Icon name="sparkles" className="h-5 w-5" />
          </span>
        }
      />
      <CardBody className="flex flex-1 flex-col gap-3">
        {isMock && <MockNotice what="Person 1's Grok agent is not connected; replies come from a rule-based stand-in." />}
        <div className="flex max-h-[28rem] min-h-48 flex-1 flex-col gap-3 overflow-y-auto">
          {messages.length === 0 && (
            <div className="flex flex-col gap-2">
              <p className="text-sm text-muted">Try:</p>
              {EXAMPLES.map((q) => (
                <button key={q} onClick={() => send(q)} className="flex items-center gap-2 rounded-xl border border-border bg-gradient-to-r from-white to-indigo-50/60 px-3 py-2.5 text-left text-sm text-foreground transition hover:border-primary/40 hover:shadow-sm">
                  <Icon name="sparkles" className="h-4 w-4 shrink-0 text-primary" />
                  {q}
                </button>
              ))}
            </div>
          )}
          {messages.map((m, i) => (
            <div
              key={i}
              className={cn(
                "max-w-[90%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm shadow-sm",
                m.role === "user" ? "bg-brand self-end rounded-br-md text-white" : "self-start rounded-bl-md border border-border bg-white text-foreground",
                m.error && "bg-danger-soft text-danger",
              )}
            >
              {m.content}
            </div>
          ))}
          {busy && (
            <div className="self-start text-primary">
              <Spinner size="sm" />
            </div>
          )}
          <div ref={endRef} />
        </div>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            send(input);
          }}
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about bridge investments…"
            className="h-10 flex-1 rounded-lg border border-border bg-surface px-3 text-sm focus:border-primary focus:outline-none focus:ring-2 focus:ring-primary"
          />
          <Button type="submit" disabled={busy || !input.trim()}>
            Send
          </Button>
        </form>
      </CardBody>
    </Card>
  );
}
