import type { ComponentProps, ReactNode } from "react";
import { AlertTriangle, CheckCircle2, CircleHelp, CircleMinus, Clock3, CloudOff, Inbox, ParkingCircle, Car, EyeOff } from "lucide-react";

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="page-heading"><h1>{title}</h1>{children}</div>;
}

export function Card({ className = "", ...props }: ComponentProps<"div">) {
  return <div className={`surface ${className}`} {...props} />;
}

const states = {
  free: ParkingCircle, occupied: Car, unknown: CircleHelp, unobserved: EyeOff,
  error: AlertTriangle, offline: CloudOff, stale: Clock3, disabled: CircleMinus,
  fresh: CheckCircle2,
};

export function StatusBadge({ state }: { state: keyof typeof states }) {
  const Icon = states[state];
  return <span className="badge" data-state={state}><Icon size={15} aria-hidden="true" />{state}</span>;
}

export function MetricCard({ label, value, children }: { label: string; value: ReactNode; children?: ReactNode }) {
  return <Card><dl><dt>{label}</dt><dd className="metric">{value ?? "—"}</dd></dl>{children}</Card>;
}

export function Button({ type = "button", className = "", ...props }: ComponentProps<"button">) {
  return <button type={type} className={`pv-button ${className}`} {...props} />;
}

export function Select({ label, ...props }: ComponentProps<"select"> & { label: string }) {
  return <label className="field">{label}<select {...props} /></label>;
}

export function LoadingSkeleton() {
  return <div role="status" className="skeleton"><span className="sr-only">Loading…</span></div>;
}

type Message = { title: string; children?: ReactNode };
export function EmptyState({ title, children }: Message) {
  return <Card className="notice"><Inbox aria-hidden="true" /><h2>{title}</h2>{children}</Card>;
}

export function ErrorState({ title, children }: Message) {
  return <Card role="alert" className="notice"><AlertTriangle aria-hidden="true" /><h2>{title}</h2>{children}</Card>;
}

export function ChartContainer({ title, children }: Message) {
  return <figure className="surface"><figcaption>{title}</figcaption><div className="plot">{children}</div></figure>;
}

export function DataTable({ title, children }: Message) {
  return (
    <div className="table-wrap" role="region" aria-label={title} tabIndex={0}>
      <table><caption className="sr-only">{title}</caption>{children}</table>
    </div>
  );
}
