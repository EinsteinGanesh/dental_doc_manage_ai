import type { Metadata } from "next";
import { Navbar } from "@/components/Navbar";
import { ServerStatusBanner } from "@/components/ServerStatusBanner";
import { StaffRoleProvider } from "@/lib/staffRole";
import "./globals.css";

export const metadata: Metadata = {
  title: "Dental Hospital AI — Clinic Operations",
  description: "Tamil-first front-desk check-in, clinical safety, and doctor revenue dashboard",
  manifest: "/manifest.json",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ta">
      <body className="bg-[#f8fafc] text-slate-900 antialiased">
        <StaffRoleProvider>
          <ServerStatusBanner />
          <div className="min-h-screen md:flex">
            <Navbar />
            <div className="flex-1 min-w-0">{children}</div>
          </div>
        </StaffRoleProvider>
      </body>
    </html>
  );
}
