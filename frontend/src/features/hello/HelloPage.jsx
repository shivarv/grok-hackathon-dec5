import { useEffect, useState } from "react";
import { request } from "../../api/client.js";
import { Badge, Card, CardBody } from "../../components/ui";

/** Minimal landing page: proves the frontend deployed and shows whether the API is reachable. */
export default function HelloPage() {
  const [api, setApi] = useState("checking");

  useEffect(() => {
    request("/health")
      .then(() => setApi("online"))
      .catch(() => setApi("offline"));
  }, []);

  const badge = {
    checking: { variant: "neutral", label: "Checking API…" },
    online: { variant: "success", label: "API online" },
    offline: { variant: "danger", label: "API not connected" },
  }[api];

  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <Card className="w-full max-w-md text-center">
        <CardBody className="flex flex-col items-center gap-3 py-10">
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Hello, world 👋</h1>
          <p className="text-sm text-muted">React + Tailwind is live.</p>
          <Badge variant={badge.variant}>{badge.label}</Badge>
        </CardBody>
      </Card>
    </div>
  );
}
