import { useEffect, useState } from "react";
import { api, type Evidence } from "../api";

export function Profile() {
  const [items, setItems] = useState<Evidence[]>([]);
  const [status, setStatus] = useState("");
  const refresh = () => api.profile().then((p) => setItems(p.evidence));
  useEffect(() => {
    void refresh();
  }, []);

  const sections = items.reduce<Record<string, Evidence[]>>((acc, e) => {
    (acc[e.section] ??= []).push(e);
    return acc;
  }, {});

  return (
    <div className="page">
      <section className="card">
        <h3>Your experience ({items.length} evidence items)</h3>
        <p className="muted small">
          Agents can only claim what is written here. Upload your resume, project write-ups and achievements (.md, .txt or
          .pdf). Each bullet becomes a piece of evidence that generated bullets must cite.
        </p>
        <label className="button">
          Upload resume / notes
          <input
            type="file"
            hidden
            accept=".md,.txt,.pdf"
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              setStatus("Indexing…");
              const r = await api.uploadProfile(f);
              setStatus(`${r.file} added · ${r.evidence_items} evidence items indexed`);
              await refresh();
            }}
          />
        </label>
        <span className="muted small"> {status}</span>
      </section>
      {Object.entries(sections).map(([section, evs]) => (
        <section key={section} className="card">
          <h4>{section}</h4>
          <ul className="small">
            {evs.map((e) => (
              <li key={e.id}>{e.text}</li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
