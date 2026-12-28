import { LayoutDashboard, ScanLine, ChartNoAxesCombined, Cpu, Settings2 } from "lucide-react";

export const sections = [
  { href: "/", title: "Overview", icon: LayoutDashboard, detail: "Parking occupancy and camera health at a glance.", feature: "Occupancy overview" },
  { href: "/live", title: "Live Monitoring", icon: ScanLine, detail: "Inspect annotated captures and individual parking spaces.", feature: "Camera observations" },
  { href: "/analytics", title: "Analytics", icon: ChartNoAxesCombined, detail: "Explore occupancy trends and observation coverage.", feature: "Occupancy history" },
  { href: "/benchmark", title: "Model Benchmark", icon: Cpu, detail: "Compare detection accuracy and inference speed.", feature: "Model comparison" },
  { href: "/settings", title: "Parking Settings", icon: Settings2, detail: "Review camera configurations and parking regions.", feature: "Configuration viewer" },
] as const;
