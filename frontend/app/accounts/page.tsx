"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { api, errorMessage, fmtMoney, type Account } from "@/lib/api";

export default function AccountsPage() {
  const [items, setItems] = useState<Account[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Account[]>("/api/v1/accounts").then(setItems).catch((e) => setError(errorMessage(e)));
  }, []);

  const total = items?.reduce((n, a) => n + a.balance_cents, 0) ?? 0;

  return (
    <Shell>
      <h1 className="mb-1">Accounts</h1>
      {items && <p className="mb-6 text-sm text-slate-500">Total balance {fmtMoney(total)}</p>}
      {error && <p className="error">{error}</p>}
      <ul className="grid gap-4 sm:grid-cols-2">
        {items?.map((a) => (
          <li key={a.id}>
            <Link href={`/accounts/${encodeURIComponent(a.id)}`} className="card block h-full hover:border-emerald-300">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="font-medium">{a.name}</div>
                  <div className="font-mono text-xs text-slate-500">{a.sort_code} · {a.account_number}</div>
                </div>
                <span className="rounded bg-slate-100 px-2 py-0.5 text-xs capitalize text-slate-600">{a.kind}</span>
              </div>
              <div className="mt-4 text-2xl font-semibold">{fmtMoney(a.balance_cents)}</div>
              {a.kind === "current" && a.overdraft_limit_cents > 0 && (
                <div className="text-xs text-slate-500">{fmtMoney(a.available_cents)} available</div>
              )}
              {a.kind === "savings" && a.interest_rate_bp > 0 && (
                <div className="text-xs text-slate-500">{(a.interest_rate_bp / 100).toFixed(2)}% AER</div>
              )}
            </Link>
          </li>
        ))}
      </ul>
    </Shell>
  );
}
