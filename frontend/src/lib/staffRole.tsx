"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { isAuthConfigured, supabase } from "@/lib/supabaseClient";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type StaffRole = "doctor" | "admin" | "nurse" | "front_desk" | string;

interface StaffRoleState {
  id: string | null;
  fullName: string | null;
  role: StaffRole | null;
  isDoctorOrAdmin: boolean;
  loading: boolean;
}

const StaffRoleContext = createContext<StaffRoleState>({
  id: null,
  fullName: null,
  role: null,
  isDoctorOrAdmin: false,
  loading: true,
});

export async function getAuthHeaders(): Promise<Record<string, string>> {
  if (!supabase) return {};
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function StaffRoleProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<StaffRoleState>({
    id: null,
    fullName: null,
    role: isAuthConfigured ? null : "doctor",
    isDoctorOrAdmin: !isAuthConfigured,
    loading: isAuthConfigured,
  });

  useEffect(() => {
    if (!isAuthConfigured || !supabase) {
      setState({
        id: "dev-doctor",
        fullName: "Doctor (Dev)",
        role: "doctor",
        isDoctorOrAdmin: true,
        loading: false,
      });
      return;
    }

    const sb = supabase;
    let active = true;

    async function loadRole() {
      const { data } = await sb.auth.getSession();
      const session = data.session;
      if (!session) {
        if (active) {
          setState({
            id: null,
            fullName: null,
            role: null,
            isDoctorOrAdmin: false,
            loading: false,
          });
        }
        return;
      }

      try {
        const res = await fetch(`${API_BASE}/api/v1/auth/me`, {
          headers: { Authorization: `Bearer ${session.access_token}` },
          cache: "no-store",
        });
        if (res.ok) {
          const me = await res.json();
          const r = me.role || "nurse";
          if (active) {
            setState({
              id: me.id || session.user.id,
              fullName: me.full_name || session.user.email || "Staff",
              role: r,
              isDoctorOrAdmin: r === "doctor" || r === "admin",
              loading: false,
            });
          }
          return;
        }
      } catch {
        // Fallback to direct Supabase staff_profiles lookup
      }

      const { data: prof } = await sb
        .from("staff_profiles")
        .select("id, full_name, role")
        .eq("id", session.user.id)
        .maybeSingle();

      const fallbackRole = prof?.role || "nurse";
      if (active) {
        setState({
          id: session.user.id,
          fullName: prof?.full_name || session.user.email || "Staff",
          role: fallbackRole,
          isDoctorOrAdmin: fallbackRole === "doctor" || fallbackRole === "admin",
          loading: false,
        });
      }
    }

    loadRole();
    const { data: sub } = sb.auth.onAuthStateChange(() => {
      loadRole();
    });

    return () => {
      active = false;
      sub.subscription.unsubscribe();
    };
  }, []);

  return <StaffRoleContext.Provider value={state}>{children}</StaffRoleContext.Provider>;
}

export function useStaffRole(): StaffRoleState {
  return useContext(StaffRoleContext);
}
