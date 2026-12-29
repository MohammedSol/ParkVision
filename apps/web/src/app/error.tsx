"use client";

import { Button, ErrorState } from "@/components/ui/primitives";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return <ErrorState title="This page couldn’t load"><Button onClick={reset}>Try again</Button></ErrorState>;
}
