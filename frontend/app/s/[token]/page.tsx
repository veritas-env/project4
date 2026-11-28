"use client";

import { use, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { api, CATEGORY_LABEL, errorMessage, fmtDate, fmtMonth, fmtMoney, type Statement } from "@/lib/api";

export default function SharedStatementPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = use(params);
  const [st, setSt] = useState<Statement | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Statement>(`/api/v1/shared/statements/${encodeURIComponent(token)}`).then(setSt).catch((e) => setError(errorMessage(e)));
  }, [token]);

  return (
    <Shell chrome={false}>
      <div className="mb-6 flex items-center gap-2">
        <span className="inline-block h-6 w-6 rounded bg-emerald-600 text-center text-sm leading-6 text-white">F</span>
        <span className="font-semibold">FinTrust</span>
        <span className="text-sm text-slate-500">— shared statement</span>
      </div>
      {error && <p className="error">{error}</p>}
      {st && (
        <div className="card">
          <div className="mb-4 flex flex-wrap items-end justify-between gap-3 border-b border-slate-100 pb-4">
            <div>
              <h1>{st.account_name}</h1>
              <p className="text-sm text-slate-600">{st.holder}</p>
              <p className="font-mono text-xs text-slate-500">{st.sort_code} · {st.account_number}</p>
            </div>
            <div className="text-right text-sm">
              <div className="font-medium">{fmtMonth(st.month)}</div>
              <div className="text-slate-500">In {fmtMoney(st.money_in_cents)} · Out {fmtMoney(st.money_out_cents)}</div>
            </div>
          </div>
          <div className="mb-3 flex justify-between text-sm">
            <span className="text-slate-500">Opening balance</span><span>{fmtMoney(st.opening_balance_cents)}</span>
          </div>
          <ul className="divide-y divide-slate-100 text-sm">
            {st.transactions.map((t) => (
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
          <div className="mt-3 flex justify-between border-t border-slate-100 pt-3 text-sm font-medium">
            <span>Closing balance</span><span>{fmtMoney(st.closing_balance_cents)}</span>
          </div>
          <p className="mt-4 text-xs text-slate-400">This is a read-only statement shared with you. Do not forward this link.</p>
        </div>
      )}
    </Shell>
  );
}
