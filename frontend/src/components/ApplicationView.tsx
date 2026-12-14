import { useState } from "react";
import { api, type Application } from "../api";

function Copy({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      className="secondary small-btn"
      onClick={async () => {
        await navigator.clipboard.writeText(text);
        setDone(true);
        setTimeout(() => setDone(false), 1500);
      }}
    >
      {done ? "Copied ✓" : "Copy"}
    </button>
  );
}

function Gauge({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const color = pct >= 70 ? "var(--good)" : pct >= 45 ? "var(--warn)" : "var(--bad)";
  return (
    <div className="gauge" style={{ background: `conic-gradient(${color} ${pct * 3.6}deg, #eceef3 0deg)` }}>
      <div className="gauge-inner">
        <strong>{pct}%</strong>
        <span className="muted small">match</span>
      </div>
    </div>
  );
}

export function ApplicationView({ app }: { app: Application }) {
  const [openReq, setOpenReq] = useState<string | null>(null);
  const bulletsText = app.draft.bullets.map((b) => `• ${b.text}`).join("\n");
  return (
    <div className="result">
      <section className="card hero">
        <Gauge value={app.match_score} />
        <div>
          <h2>
            {app.analysis.role_title} <span className="muted">at {app.analysis.company}</span>
          </h2>
          <div className="row">
            <span className={`pill ${app.approved ? "good" : "warn"}`}>
              {app.approved ? "Critic approved" : "Needs your review"}
            </span>
            <span className="muted small">
              {app.revisions} revision(s) · {app.latency_ms} ms · {app.trace.filter((t) => t === "matcher").length}{" "}
              parallel matcher agents
            </span>
            <a className="small" href={api.exportUrl(app.id)} target="_blank" rel="noreferrer">
              Export .md
            </a>
          </div>
          {app.gaps.length > 0 && (
            <p className="small">
              <strong>Gaps to prepare for:</strong> {app.gaps.join(" · ")}
            </p>
          )}
        </div>
      </section>

      <div className="grid2">
        <section className="card">
          <div className="row between">
            <h3>Tailored resume bullets</h3>
            <Copy text={bulletsText} />
          </div>
          {app.draft.bullets.length === 0 && <p className="muted">No bullets: the profile has no evidence for this role.</p>}
          <ul className="bullets">
            {app.draft.bullets.map((b, i) => (
              <li key={i}>
                {b.text}
                <div className="evidence-refs">
                  {b.evidence.map((e) => (
                    <span key={e.id} className="ev" title={`${e.section}\n${e.text}`}>
                      ↳ {e.section.split(":")[0]}
                    </span>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        </section>

        <section className="card">
          <div className="row between">
            <h3>Cover note</h3>
            <Copy text={app.draft.cover_note} />
          </div>
          <p className="cover">{app.draft.cover_note}</p>
          <p className="muted small">{app.draft.cover_note.split(/\s+/).filter(Boolean).length} words</p>
        </section>
      </div>

      <section className="card">
        <h3>Requirement coverage</h3>
        <table>
          <tbody>
            {app.matches.map((m) => (
              <tr key={m.requirement} className="clickable" onClick={() => setOpenReq(openReq === m.requirement ? null : m.requirement)}>
                <td style={{ width: 28 }}>{m.covered ? "✅" : "❌"}</td>
                <td>
                  {m.requirement} <span className="muted small">({m.kind === "must" ? "must-have" : "nice-to-have"})</span>
                  {openReq === m.requirement && (
                    <div className="small">
                      {m.evidence.map((e) => (
                        <div key={e.id} className="ev-line">
                          <strong>{e.section}:</strong> {e.text}
                        </div>
                      ))}
                      {!m.covered && <div className="muted">No direct evidence in your profile. {m.reason}</div>}
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="card">
        <h3>Critic rounds</h3>
        {app.critiques.map((c) => (
          <div key={c.round} className="critique">
            <span className={`pill ${c.approved ? "good" : "bad"}`}>
              Round {c.round}: {c.approved ? "approved" : "revise"}
            </span>
            <ul className="small">
              {c.issues.map((i, k) => (
                <li key={k}>{i}</li>
              ))}
            </ul>
          </div>
        ))}
        <div className="trace">
          {app.trace.map((t, i) => (
            <span key={i} className={`node node-${t}`}>
              {t}
            </span>
          ))}
        </div>
      </section>
    </div>
  );
}
