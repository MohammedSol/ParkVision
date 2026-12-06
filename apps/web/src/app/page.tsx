import { BackendStatus } from "@/components/backend-status";
import { getBackendHealth } from "@/lib/backend";

export const dynamic = "force-dynamic";

export default async function Home() {
  const health = await getBackendHealth();

  return (
    <main className="mx-auto flex min-h-svh max-w-4xl flex-col justify-center px-6 py-16 sm:px-12">
      <p className="font-mono text-xs tracking-[0.2em] text-teal-300 uppercase">
        Sprint 0 — Infrastructure
      </p>
      <h1 className="mt-5 text-5xl font-semibold tracking-tight sm:text-7xl">ParkVision</h1>
      <p className="mt-3 text-xl font-medium text-teal-200">
        Real-Time Parking Occupancy Detection &amp; Analytics
      </p>
      <p className="mt-6 max-w-xl text-lg leading-relaxed text-slate-300">
        ParkVision détectera et analysera l’occupation des places de stationnement
        en temps réel à partir de flux vidéo.
      </p>
      <BackendStatus health={health} />
    </main>
  );
}
