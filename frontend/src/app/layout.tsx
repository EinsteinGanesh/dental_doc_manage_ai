import type { Metadata } from "next";
import { Navbar } from "@/components/Navbar";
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
      <body className="bg-slate-100 text-slate-900 antialiased">
        <StaffRoleProvider>
          <Navbar />
          {children}
        </StaffRoleProvider>
      </body>
    </html>
  );
}
