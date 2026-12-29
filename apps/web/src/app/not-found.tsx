import Link from "next/link";
import { EmptyState } from "@/components/ui/primitives";

export default function NotFound() {
  return <EmptyState title="Page not found"><Link href="/">Return to overview</Link></EmptyState>;
}
