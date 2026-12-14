"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { isAuthConfigured, supabase } from "@/lib/supabaseClient";
import { useStaffRole } from "@/lib/staffRole";

function formatRoleLabel(role: string | null): string {
  if (role === "doctor") return "Doctor";
  if (role === "admin") return "Admin";
  if (role === "nurse") return "Nurse";
  if (role === "front_desk") return "Front Desk";
  return role || "Staff";
}

const NAV_ITEMS = [
  { href: "/", label: "Front Desk", sub: "வரவேற்பு", icon: "🏥" },
  { href: "/doctor", label: "Doctor & Schedule", sub: "மருத்துவர்", icon: "🩺" },
  { href: "/patients", label: "Patients", sub: "நோயாளிகள்", icon: "👥" },
  { href: "/inventory", label: "Inventory", sub: "மருந்து இருப்பு", icon: "💊" },
  { href: "/lab", label: "Dental Lab", sub: "லேப்", icon: "🧪" },
];

export function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [mobileOpen, setMobileOpen] = useState(false);
  const { fullName, role } = useStaffRole();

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

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  // Public self-booking page keeps a minimal patient header
  if (pathname === "/book") {
    return (
      <nav className="bg-white border-b border-slate-200 px-4 py-3 shadow-xs">
        <div className="mx-auto max-w-2xl flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold text-lg text-slate-900">
            <span>🦷</span>
            <span>Dental Hospital — Online Booking</span>
          </div>
        </div>
      </nav>
    );
  }

  if (pathname === "/login") {
    return null;
  }

  async function handleSignOut() {
    if (!supabase) return;
    await supabase.auth.signOut();
    setUserEmail(null);
    router.push("/login");
  }

  const displayName = fullName || (userEmail ? userEmail.split("@")[0] : "Clinic Staff");
  const roleLabel = formatRoleLabel(role);

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-white">
      <div>
        {/* Clinic Brand */}
        <div className="flex items-center gap-2.5 px-5 py-4 border-b border-slate-100">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#e8f1ff] text-lg">
            🦷
          </span>
          <div>
            <p className="text-sm font-bold text-slate-900 leading-tight">DentalCare AI</p>
            <p className="text-[11px] font-medium text-slate-400">Clinic Operations</p>
          </div>
        </div>

        {/* User Profile Card (eDoc style) */}
        <div className="px-5 py-5 border-b border-slate-100 space-y-3">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-slate-100 text-slate-600 font-bold text-base border border-slate-200">
              {displayName.charAt(0).toUpperCase()}
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-bold text-slate-900">{displayName}</p>
              <p className="truncate text-xs text-slate-400">{userEmail || "Local Dev"}</p>
              {role && (
                <span className="mt-1 inline-block rounded-full bg-[#e8f1ff] px-2 py-0.5 text-[10px] font-bold text-[#1d6ce0]">
                  {roleLabel}
                </span>
              )}
            </div>
          </div>

          {isAuthConfigured && userEmail ? (
            <button
              type="button"
              onClick={handleSignOut}
              className="w-full rounded-lg bg-[#e8f1ff] py-2 text-xs font-bold text-[#1d6ce0] hover:bg-rose-50 hover:text-rose-700 transition"
            >
              Log out
            </button>
          ) : (
            <Link
              href="/login"
              className="block w-full rounded-lg bg-[#e8f1ff] py-2 text-center text-xs font-bold text-[#1d6ce0] hover:bg-[#dceaff] transition"
            >
              🔐 Staff Login
            </Link>
          )}
        </div>

        {/* Vertical Navigation */}
        <nav className="py-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-3 px-5 py-3 text-sm font-semibold transition ${
                  active
                    ? "border-r-4 border-[#1d6ce0] bg-[#f4f8ff] text-[#1d6ce0]"
                    : "text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                }`}
              >
                <span className="text-base">{item.icon}</span>
                <div className="leading-tight">
                  <span className="block">{item.label}</span>
                  <span className="block text-[11px] font-normal opacity-75">{item.sub}</span>
                </div>
              </Link>
            );
          })}
        </nav>
      </div>

      {/* Quick Patient Self-Booking Link */}
      <div className="p-4 border-t border-slate-100">
        <Link
          href="/book"
          target="_blank"
          className="flex items-center justify-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100 transition"
        >
          <span>🌐</span>
          <span>Patient Self-Book Page</span>
        </Link>
      </div>
    </div>
  );

  return (
    <>
      {/* Mobile / Tablet Top Header */}
      <div className="md:hidden sticky top-0 z-30 flex items-center justify-between bg-white border-b border-slate-200 px-4 py-3">
        <div className="flex items-center gap-2 font-bold text-slate-900">
          <span>🦷</span>
          <span>DentalCare AI</span>
          {role && (
            <span className="rounded-full bg-[#e8f1ff] px-2 py-0.5 text-[10px] font-bold text-[#1d6ce0]">
              {roleLabel}
            </span>
          )}
        </div>
        <button
          type="button"
          onClick={() => setMobileOpen((v) => !v)}
          className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm font-semibold text-slate-700"
        >
          {mobileOpen ? "✕ Close" : "☰ Menu"}
        </button>
      </div>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="md:hidden fixed inset-0 z-40 flex">
          <div className="w-64 bg-white border-r border-slate-200 shadow-xl h-full overflow-y-auto">
            {sidebarContent}
          </div>
          <div
            className="flex-1 bg-slate-900/30"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      {/* Desktop Fixed Sidebar */}
      <aside className="hidden md:flex md:w-64 md:shrink-0 md:flex-col border-r border-slate-200 bg-white min-h-screen sticky top-0 h-screen overflow-y-auto">
        {sidebarContent}
      </aside>
    </>
  );
}
