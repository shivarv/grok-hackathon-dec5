import { useState } from "react";
import { tpApi } from "../../api/tippingPointApi.js";
import { Alert, Button, Input } from "../../components/ui";

/** Approve / Edit / Reject a draft recommendation; writes to the backend audit log. */
export default function AuditControls({ bridgeId, recommendation, assumptions }) {
  const [reviewer, setReviewer] = useState("");
  const [note, setNote] = useState("");
  const [saved, setSaved] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (action) => {
    if (!reviewer.trim()) {
      setError("Enter the reviewer's name first.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const entry = await tpApi.addAudit({ bridge_id: bridgeId, recommendation, action, reviewer: reviewer.trim(), note, assumptions });
      setSaved(entry);
      setNote("");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-foreground">
        Draft recommendation: <span className="font-semibold">{recommendation}</span>
      </p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Input label="Reviewer" placeholder="Name" value={reviewer} onChange={(e) => setReviewer(e.target.value)} />
        <Input label="Note (optional)" placeholder="Reason or edit" value={note} onChange={(e) => setNote(e.target.value)} />
      </div>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" onClick={() => submit("approve")} loading={busy}>Approve</Button>
        <Button size="sm" variant="secondary" onClick={() => submit("edit")} disabled={busy}>Approve with edits</Button>
        <Button size="sm" variant="danger" onClick={() => submit("reject")} disabled={busy}>Reject</Button>
      </div>
      {error && <Alert variant="danger">{error}</Alert>}
      {saved && (
        <Alert variant="success">
          Logged “{saved.action}” by {saved.reviewer} at {new Date(saved.timestamp).toLocaleString()}. Draft support only, not an official MassDOT decision.
        </Alert>
      )}
    </div>
  );
}
