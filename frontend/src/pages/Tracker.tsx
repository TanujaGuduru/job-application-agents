import { useEffect, useState } from "react";
import { api, STATUSES, type Application, type ApplicationRow } from "../api";
import { ApplicationView } from "../components/ApplicationView";

export function Tracker() {
  const [rows, setRows] = useState<ApplicationRow[]>([]);
  const [open, setOpen] = useState<Application | null>(null);
  const refresh = () => api.list().then(setRows);
  useEffect(() => {
    void refresh();
  }, []);

  if (open)
    return (
      <div className="page">
        <button className="link" onClick={() => setOpen(null)}>
          ← Back to tracker
        </button>
        <ApplicationView app={open} />
      </div>
    );

  return (
    <div className="page">
      <section className="card">
        <h3>Applications</h3>
        {rows.length === 0 && <p className="muted">No applications yet.</p>}
        <table>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>
                  <button className="link" onClick={() => api.get(r.id).then(setOpen)}>
                    <strong>{r.role_title}</strong>
                  </button>
                  <div className="muted small">
                    {r.company} · {new Date(r.created_at).toLocaleDateString()}
                  </div>
                </td>
                <td>
                  <span className={`pill ${r.match_score >= 0.7 ? "good" : r.match_score >= 0.45 ? "warn" : "bad"}`}>
                    {(r.match_score * 100).toFixed(0)}% match
                  </span>
                </td>
                <td>
                  <select
                    value={r.status}
                    onChange={async (e) => {
                      await api.setStatus(r.id, e.target.value);
                      await refresh();
                    }}
                  >
                    {STATUSES.map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                </td>
                <td>
                  <button
                    className="link danger-link"
                    onClick={async () => {
                      await api.remove(r.id);
                      await refresh();
                    }}
                  >
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}
