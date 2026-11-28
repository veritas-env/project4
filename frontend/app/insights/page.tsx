"use client";

import { useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { api, CATEGORY_LABEL, errorMessage, fmtDate, fmtMonth, fmtMoney, type Insights } from "@/lib/api";

export default function InsightsPage() {
  const [data, setData] = useState<Insights | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Insights>("/api/v1/insights").then(setData).catch((e) => setError(errorMessage(e)));
  }, []);

  const max = data ? Math.max(1, ...data.by_category.map((c) => c.spent_cents)) : 1;

  return (
    <Shell>
      <h1 className="mb-1">Insights</h1>
      {data && <p className="mb-6 text-sm text-slate-500">{fmtMonth(data.month)} · across all your accounts</p>}
      {error && <p className="error">{error}</p>}
      {data && (
        <>
          <div className="mb-6 grid gap-4 sm:grid-cols-2">
            <div className="card p-4"><div className="text-2xl font-semibold text-emerald-700">{fmtMoney(data.money_in_cents)}</div><div className="text-xs text-slate-500">Money in</div></div>
            <div className="card p-4"><div className="text-2xl font-semibold">{fmtMoney(data.money_out_cents)}</div><div className="text-xs text-slate-500">Money out</div></div>
          </div>
          <div className="grid gap-6 lg:grid-cols-2">
            <section className="card">
              <h2 className="mb-3">Spending by category</h2>
              <ul className="space-y-2 text-sm">
                {data.by_category.length === 0 && <li className="text-slate-500">No spending this month.</li>}
                {data.by_category.map((c) => (
                  <li key={c.category}>
                    <div className="flex justify-between"><span>{CATEGORY_LABEL[c.category] ?? c.category}</span><span>{fmtMoney(c.spent_cents)}</span></div>
                    <div className="mt-1 h-2 rounded bg-slate-100"><div className="h-2 rounded bg-emerald-500" style={{ width: `${(c.spent_cents / max) * 100}%` }} /></div>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h2 className="mb-3">Largest payments</h2>
              <ul className="divide-y divide-slate-100 text-sm">
                {data.largest.length === 0 && <li className="py-2 text-slate-500">Nothing yet.</li>}
                {data.largest.map((t) => (
                  <li key={t.id} className="flex items-center justify-between gap-3 py-2">
                    <span className="min-w-0 truncate">{t.description}{t.counterparty ? ` · ${t.counterparty}` : ""}<span className="block text-xs text-slate-500">{fmtDate(t.posted_at)}</span></span>
                    <span className="shrink-0 font-medium">{fmtMoney(t.amount_cents)}</span>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        </>
      )}
    </Shell>
  );
}
