import { useEffect, useState } from "react";
import { api } from "../api";

interface Preset { code: string; name: string; currency: string; tax_label: string; pay_cycle: string }
interface Configuration {
  active: { country: string; industry: string; currency: string; tax_label: string; time_zone: string; pay_cycle: string };
  countries: Preset[];
  industries: { code: string; name: string }[];
}
export function SettingsPage({ owner }: { owner: boolean }) {
  const [config, setConfig] = useState<Configuration | null>(null);
  const [country, setCountry] = useState("");
  const [industry, setIndustry] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api<Configuration>("/api/universal-config").then(setConfig).catch(err => setMessage(err.message));
  }, []);
  const preset = config?.countries.find(item => item.code === country);
  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      setConfig(await api("/api/universal-config", { method: "PUT", body: JSON.stringify({ country, industry }) }));
      setCountry(""); setIndustry(""); setMessage("Configuration saved.");
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Save failed.");
    } finally { setBusy(false); }
  }
  return <section><div className="x-page-head"><h1>Settings</h1>
    {owner && <a className="x-btn" href="/api/universal-config/export" download>Export settings</a>}</div>
    {message && <p className="x-notice" role="status">{message}</p>}
    {config ? <div className="x-card"><div className="x-card-head"><h2 className="x-card-title">Business configuration</h2></div>
      <div className="x-card-body"><p>{config.active.currency} · {config.active.tax_label} · {config.active.time_zone} · {config.active.pay_cycle}</p>
      {owner && <form onSubmit={save}>
        <label className="x-field">Country preset<select className="x-select" value={country} onChange={e => setCountry(e.target.value)}>
          <option value="">Keep current ({config.active.country})</option>
          {config.countries.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}
        </select></label>
        <label className="x-field">Industry<select className="x-select" value={industry} onChange={e => setIndustry(e.target.value)}>
          <option value="">Keep current ({config.active.industry})</option>
          {config.industries.map(item => <option key={item.code} value={item.code}>{item.name}</option>)}
        </select></label>
        {preset && <p className="x-notice">Applying {preset.name} resets currency, regional settings, tax registration and payroll defaults to this preset.</p>}
        <button className="x-btn primary" disabled={busy || (!country && !industry)}>Apply settings</button>
      </form>}</div></div> : !message && <p role="status">Loading settings…</p>}
  </section>;
}
