import { useEffect, useState } from "react";
import { api, type Application } from "../api";
import { ApplicationView } from "../components/ApplicationView";

const STEPS = ["Analysing the job description", "Matching each requirement against your experience", "Writing bullets and cover note", "Critic reviewing the draft"];

export function NewApplication() {
  const [jd, setJd] = useState("");
  const [samples, setSamples] = useState<{ name: string; text: string }[]>([]);
  const [result, setResult] = useState<Application | null>(null);
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    api.samples().then(setSamples).catch(() => {});
  }, []);

  useEffect(() => {
    if (!busy) return;
    const t = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 2500);
    return () => clearInterval(t);
  }, [busy]);

  async function run() {
    setBusy(true);
    setStep(0);
    setError("");
    try {
      setResult(await api.create(jd));
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <section className="card">
        <div className="row between">
          <h3>Paste a job description</h3>
          <div className="row">
            {samples.map((s) => (
              <button key={s.name} className="secondary small-btn" onClick={() => setJd(s.text)}>
                {s.name}
              </button>
            ))}
          </div>
        </div>
        <textarea value={jd} onChange={(e) => setJd(e.target.value)} rows={9} placeholder="Paste the full job description here…" />
        <div className="row">
          <button onClick={run} disabled={busy || jd.trim().length < 40}>
            {busy ? "Agents working…" : "Tailor my application"}
          </button>
          {busy && <span className="muted">{STEPS[step]}…</span>}
          {error && <span className="error">{error}</span>}
        </div>
      </section>
      {result && <ApplicationView app={result} />}
    </div>
  );
}
