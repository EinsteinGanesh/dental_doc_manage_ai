"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { isAuthConfigured, supabase } from "@/lib/supabaseClient";

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [userEmail, setUserEmail] = useState<string | null>(null);

  useEffect(() => {
    if (!supabase) return;
    supabase.auth.getUser().then(({ data }) => {
      const email = data.user?.email ?? null;
      setUserEmail(email);
      if (isAuthConfigured && !email && pathname !== "/login" && pathname !== "/book") {
        router.push("/login");
      }
    });
  }, [pathname, router]);

  // Show a clean, patient-only header on the public self-booking page
  if (pathname === "/book") {
    return (
      <nav className="bg-emerald-900 text-white px-4 py-3 shadow-sm">
        <div className="mx-auto max-w-2xl flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold text-lg">
            <span>🦷</span>
            <span>Dental Hospital — Online Booking</span>
          </div>
        </div>
      </nav>
    );
  }

  async function handleSignOut() {
    if (!supabase) return;
    await supabase.auth.signOut();
    setUserEmail(null);
    router.push("/login");
  }

  return (
    <nav className="bg-slate-900 text-white px-4 py-3 shadow-sm">
      <div className="mx-auto max-w-6xl flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 font-bold text-lg">
          <span>🦷</span>
          <span>Dental Hospital AI</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/"
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
              pathname === "/"
                ? "bg-emerald-600 text-white"
                : "text-slate-300 hover:bg-slate-800 hover:text-white"
            }`}
          >
            🏥 வரவேற்பு / Front Desk
          </Link>
          <Link
            href="/doctor"
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
              pathname === "/doctor"
                ? "bg-emerald-600 text-white"
                : "text-slate-300 hover:bg-slate-800 hover:text-white"
            }`}
          >
            🩺 மருத்துவர் / Doctor Dashboard
          </Link>
          <Link
            href="/patients"
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
              pathname === "/patients"
                ? "bg-emerald-600 text-white"
                : "text-slate-300 hover:bg-slate-800 hover:text-white"
            }`}
          >
            👥 நோயாளிகள் / Patients
          </Link>
          <Link
            href="/inventory"
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
              pathname === "/inventory"
                ? "bg-emerald-600 text-white"
                : "text-slate-300 hover:bg-slate-800 hover:text-white"
            }`}
          >
            💊 மருந்து இருப்பு / Inventory
          </Link>
          <Link
            href="/lab"
            className={`rounded-lg px-4 py-2 text-sm font-semibold transition ${
              pathname === "/lab"
                ? "bg-emerald-600 text-white"
                : "text-slate-300 hover:bg-slate-800 hover:text-white"
            }`}
          >
            🧪 லேப் / Lab
          </Link>
          {isAuthConfigured && userEmail ? (
            <button
              onClick={handleSignOut}
              className="rounded-lg bg-slate-800 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-rose-700"
              title={userEmail}
            >
              🚪 Sign Out
            </button>
          ) : (
            <Link
              href="/login"
              className="rounded-lg px-3 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-800"
            >
              🔐 Staff Login
            </Link>
          )}
        </div>
      </div>
    </nav>
  );
}
