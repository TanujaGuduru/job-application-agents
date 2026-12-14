import { useEffect, useState } from "react";
import { api } from "./api";
import { NewApplication } from "./pages/NewApplication";
import { Profile } from "./pages/Profile";
import { Tracker } from "./pages/Tracker";

const TABS = { new: ["New application", NewApplication], tracker: ["Tracker", Tracker], profile: ["My profile", Profile] } as const;
type Tab = keyof typeof TABS;

export default function App() {
  const [tab, setTab] = useState<Tab>("new");
  const [health, setHealth] = useState<{ llm: string; profile_items: number } | null>(null);
  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth(null));
  }, []);
  const Page = TABS[tab][1];
  return (
    <div className="app">
      <header>
        <div className="brand">
          <span className="logo">✦</span> Job Application Agents
        </div>
        <nav>
          {(Object.keys(TABS) as Tab[]).map((t) => (
            <button key={t} className={t === tab ? "active" : ""} onClick={() => setTab(t)}>
              {TABS[t][0]}
            </button>
          ))}
        </nav>
        <div className="status muted small">
          <span className={`dot ${health ? "ok" : ""}`} />{" "}
          {health ? `${health.llm} · ${health.profile_items} evidence items` : "backend offline"}
        </div>
      </header>
      <main className="scroll">
        <Page key={tab} />
      </main>
    </div>
  );
}
