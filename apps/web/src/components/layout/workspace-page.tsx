import Link from "next/link";
import { ArrowUpRight, Hammer } from "lucide-react";
import { PageHeader, Card } from "../ui/primitives";
import { sections } from "./navigation";

// Decorative vehicle blueprint, independent of camera and occupancy data.
function Blueprint() {
  return (
    <svg className="blueprint" viewBox="0 0 400 250" fill="none" aria-hidden="true">
      <defs>
        <pattern id="grid" width="20" height="20" patternUnits="userSpaceOnUse">
          <path d="M20 0H0V20" stroke="currentColor" opacity=".18" />
        </pattern>
      </defs>
      <rect width="400" height="250" fill="url(#grid)" />
      <g stroke="currentColor">
        <path opacity=".35" strokeDasharray="4 6" d="M200 0v250M0 125h400" />
        <g transform="rotate(-12 200 125)">
          <path strokeWidth="2.5" d="M55 79V48h33m224 0h33v31M55 171v31h33m224 0h33v-31" />
          <path opacity=".35" d="M10 61h380M10 189h380" />
          {[1, -1].map(sign => (
            <g key={sign} transform={`translate(200 125) scale(1 ${sign})`} strokeLinejoin="round">
              <path d="M-120 0q0-40 14-46Q-86-54-50-52H64q45 1 52 16q5 11 5 36" fill="#0e3042" strokeWidth="1.8"/>
              <path d="M-106 0v-27q0-11 11-13l43-3M111 0q0-29-10-34L59-41" opacity=".6"/>
              <path d="M35 0q0-24-5-33l28-8q12 16 12 41M-60 0q0-23 4-32l-29-6q-6 7-6 38" fill="#07111F"/>
              <path d="M-54-35L-78-45H51l-23 10ZM-17-36v-9M-57-31q42-4 86 0M63-32l34 6M-118-20l8-15" />
              <path d="M49-49l-7-13q-2-6 5-4l12 16M98-41q12 1 16 22l-9-6Z" fill="currentColor" />
            </g>
          ))}
          <path strokeWidth="2" d="M11 70h378" opacity=".6" />
        </g>
      </g>
    </svg>
  );
}

export function WorkspacePage({ route }: { route: typeof sections[number]["href"] }) {
  const current = sections.find(item => item.href === route)!;
  return (
    <>
      <PageHeader title={current.title}><p>{current.detail}</p></PageHeader>
      <Card className="intro">
        <div>
          <span className="eyebrow"><Hammer size={15} /> In development</span>
          <h2>{current.feature}</h2>
          <p>This view is under construction. You can explore the workspace using the links below.</p>
        </div>
        <Blueprint />
      </Card>
      <section aria-labelledby="explore">
        <h2 id="explore">Explore the workspace</h2>
        <div className="tiles">
          {sections.filter(item => item.href !== route).map(({ href, icon: Icon, title, detail }) => (
            <Link key={href} className="surface tile" href={href}>
              <span className="tile-icon"><Icon size={22} aria-hidden="true" /></span>
              <div><h3>{title}</h3><p>{detail}</p></div>
              <ArrowUpRight size={18} aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>
    </>
  );
}
