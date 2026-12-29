import type { Metadata } from "next";
import type { ReactNode } from "react";
import { getBackendHealth } from "@/lib/backend";
import { AppShell } from "@/components/layout/app-shell";
import { Providers } from "./providers";
import "./globals.css";

export const metadata: Metadata = {
  title: "ParkVision — Real-Time Parking Occupancy Detection & Analytics",
  description: "Computer vision for parking occupancy monitoring and analysis.",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  const health = await getBackendHealth();
  return (
    <html lang="en">
      <body>
        <Providers><AppShell health={health}>{children}</AppShell></Providers>
      </body>
    </html>
  );
}
