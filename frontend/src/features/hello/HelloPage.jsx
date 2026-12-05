import { useEffect, useState } from "react";
import { request } from "../../api/client.js";
import { Badge, Card, CardBody } from "../../components/ui";

/** Minimal landing page: proves the frontend deployed and the API answers. */
export default function HelloPage() {
  const [message, setMessage] = useState(null);
  const [status, setStatus] = useState("checking");

  useEffect(() => {
    request("/hello")
      .then((data) => {
        setMessage(data.message);
        setStatus("online");
      })
      .catch(() => setStatus("offline"));
  }, []);

  const badge = {
    checking: { variant: "neutral", label: "Checking API…" },
    online: { variant: "success", label: "API online" },
    offline: { variant: "danger", label: "API not connected" },
  }[status];

  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <Card className="w-full max-w-md text-center">
        <CardBody className="flex flex-col items-center gap-3 py-10">
          <h1 className="text-3xl font-bold tracking-tight text-foreground">Hello, world 👋</h1>
          <p className="text-sm text-muted">React + Tailwind on Vercel.</p>
          {message && <p className="text-sm text-foreground">API says: “{message}”</p>}
          <Badge variant={badge.variant}>{badge.label}</Badge>
        </CardBody>
      </Card>
    </div>
  );
}
