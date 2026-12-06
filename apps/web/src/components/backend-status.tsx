import type { BackendHealth } from "@/types/health";

export function BackendStatus({ health }: { health: BackendHealth }) {
  return (
    <section
      aria-labelledby="backend-title"
      data-backend-status={health.connected ? "connected" : "unavailable"}
      className="mt-12 border-y border-slate-700 py-6"
    >
      <div className="flex items-center gap-3">
        <span aria-hidden="true" className={
          health.connected ? "size-2 rounded-full bg-teal-400" : "size-2 rounded-full bg-amber-400"
        } />
        <h2 id="backend-title" className="font-semibold">
          {health.connected ? "Backend connecté" : "Backend indisponible"}
        </h2>
      </div>
      <p className="mt-2 text-sm leading-relaxed text-slate-300">
        {health.connected
          ? `L’API FastAPI répond · version ${health.version}`
          : "La vérification a échoué. Vérifiez que FastAPI est démarré, puis actualisez la page."}
      </p>
    </section>
  );
}
