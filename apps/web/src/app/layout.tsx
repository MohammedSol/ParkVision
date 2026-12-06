import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "ParkVision — Real-Time Parking Occupancy Detection & Analytics",
  description: "Détection et analyse de l’occupation du stationnement en temps réel.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return <html lang="fr"><body>{children}</body></html>;
}
