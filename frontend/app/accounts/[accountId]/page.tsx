"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import {
  api, CATEGORY_LABEL, errorMessage, fmtDate, fmtMonth, fmtMoney,
  type Account, type Share, type StatementMonth, type Transaction,
} from "@/lib/api";

export default function AccountPage({ params }: { params: Promise<{ accountId: string }> }) {
  const { accountId } = use(params);
  const [account, setAccount] = useState<Account | null>(null);
  const [txs, setTxs] = useState<Transaction[]>([]);
  const [months, setMonths] = useState<StatementMonth[]>([]);
  const [shares, setShares] = useState<Share[]>([]);
  const [error, setError] = useState<string | null>(null);

  const base = `/api/v1/accounts/${encodeURIComponent(accountId)}`;

  function loadShares() {
    api<Share[]>(`${base}/shares`).then(setShares).catch(() => {});
    api<StatementMonth[]>(`${base}/statements`).then(setMonths).catch(() => {});
  }
  useEffect(() => {
    api<Account>(base).then(setAccount).catch((e) => setError(errorMessage(e)));
    api<Transaction[]>(`${base}/transactions?limit=50`).then(setTxs).catch(() => {});
    loadShares();
  }, [accountId]);

  async function share(month: string) {
    setError(null);
    try {
      await api(`${base}/statements/${month}/share`, { method: "POST", json: { recipient: "", days: 30 } });
      loadShares();
    } catch (e) {
      setError(errorMessage(e));
    }
  }
  async function revoke(id: string) {
    try {
      await api(`${base}/shares/${id}`, { method: "DELETE" });
      loadShares();
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  const activeShare = (month: string) => shares.find((s) => s.month === month && !s.revoked);

  return (
    <Shell>
      {error && <p className="error mb-4">{error}</p>}
      <Link href="/accounts" className="text-sm text-emerald-700 hover:underline">← Accounts</Link>
      {account && (
        <>
          <div className="mb-6 mt-2 flex items-end justify-between gap-3">
            <div>
              <h1>{account.name}</h1>
              <p className="font-mono text-sm text-slate-500">{account.sort_code} · {account.account_number}</p>
            </div>
            <div className="text-right">
              <div className="text-2xl font-semibold">{fmtMoney(account.balance_cents)}</div>
              <div className="text-xs text-slate-500">{fmtMoney(account.available_cents)} available</div>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <section className="card lg:col-span-2">
              <h2 className="mb-3">Recent transactions</h2>
              <ul className="divide-y divide-slate-100 text-sm">
                {txs.length === 0 && <li className="py-2 text-slate-500">No transactions.</li>}
                {txs.map((t) => (
                  <li key={t.id} className="flex items-center justify-between gap-3 py-2">
                    <span className="min-w-0">
                      <span className="block truncate">{t.description}{t.counterparty ? ` · ${t.counterparty}` : ""}</span>
                      <span className="text-xs text-slate-500">{fmtDate(t.posted_at)} · {CATEGORY_LABEL[t.category] ?? t.category}</span>
                    </span>
                    <span className="shrink-0 text-right">
                      <span className={`block font-medium ${t.amount_cents < 0 ? "text-slate-900" : "text-emerald-700"}`}>{fmtMoney(t.amount_cents)}</span>
                      <span className="text-xs text-slate-500">{fmtMoney(t.balance_after_cents)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </section>

            <section className="card">
              <h2 className="mb-3">Statements</h2>
              <ul className="space-y-3 text-sm">
                {months.length === 0 && <li className="text-slate-500">No statements yet.</li>}
                {months.map((m) => {
                  const sh = activeShare(m.month);
                  return (
                    <li key={m.month} className="border-b border-slate-100 pb-3 last:border-0">
                      <div className="flex items-center justify-between gap-2">
                        <span>{fmtMonth(m.month)}</span>
                        <span className="text-xs text-slate-500">{m.transactions} txns</span>
                      </div>
                      <div className="mt-1 flex items-center gap-3">
                        <a className="text-emerald-700 hover:underline" href={`${base}/statements/${m.month}/csv`}>Download CSV</a>
                        {sh ? (
                          <>
                            <a className="text-emerald-700 hover:underline" href={sh.url} target="_blank" rel="noreferrer">Shared link</a>
                            <button className="text-slate-500 hover:underline" onClick={() => revoke(sh.id)}>Revoke</button>
                          </>
                        ) : (
                          <button className="text-slate-500 hover:underline" onClick={() => share(m.month)}>Share</button>
                        )}
                      </div>
                      {sh && <p className="mt-1 text-xs text-slate-400">Viewed {sh.view_count}× · expires {fmtDate(sh.expires_at)}</p>}
                    </li>
                  );
                })}
              </ul>
            </section>
          </div>
        </>
      )}
    </Shell>
  );
}
