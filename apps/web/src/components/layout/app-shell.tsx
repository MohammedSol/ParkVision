"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu, X, Scan, PanelLeft, ChevronRight } from "lucide-react";
import type { BackendHealth } from "@/types/health";
import { BackendStatus } from "../backend-status";
import { sections } from "./navigation";

function Sidebar({ close }: { close?: () => void }) {
  const path = usePathname();
  return (
    <div className="rail">
      <div className="brand">
        <div className="mark"><Scan size={40} strokeWidth={1.6} /><b>P</b></div>
        <div>Park<span>Vision</span><small>Parking Intelligence</small></div>
        {close && <button className="icon-btn" aria-label="Close navigation" onClick={close}><X /></button>}
      </div>
      <nav aria-label="Main">
        <p className="eyebrow">Workspace</p>
        {sections.map(({ href, title, icon: Icon }) => (
          <Link key={href} href={href} aria-current={path === href ? "page" : undefined} onClick={close}>
            <Icon size={19} aria-hidden="true" />{title}
          </Link>
        ))}
      </nav>
      <div className="rail-footer">ParkVision <span>/</span> Computer Vision</div>
    </div>
  );
}

function MobileNavigation() {
  const ref = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const wide = matchMedia("(min-width: 960px)");
    const dismiss = () => { if (wide.matches) ref.current?.close(); };
    wide.addEventListener("change", dismiss);
    return () => wide.removeEventListener("change", dismiss);
  }, []);
  return (
    <div className="mobile">
      <button className="icon-btn" aria-label="Open navigation" aria-expanded={open}
        aria-controls="drawer" onClick={() => { ref.current?.showModal(); setOpen(true); }}>
        <Menu />
      </button>
      <dialog id="drawer" ref={ref} aria-label="Workspace navigation" onClose={() => setOpen(false)}
        onClick={event => { if (event.target === event.currentTarget) ref.current?.close(); }}>
        <Sidebar close={() => ref.current?.close()} />
      </dialog>
    </div>
  );
}

function Header({ health }: { health: BackendHealth }) {
  const path = usePathname();
  const current = sections.find(item => item.href === path);
  return (
    <header className="topbar">
      <MobileNavigation />
      <div className="trail"><PanelLeft size={17} /> Workspace <ChevronRight size={14} />
        <span>{current?.title ?? "Page not found"}</span>
      </div>
      <strong className="mobile">Park<span>Vision</span></strong>
      <BackendStatus health={health} />
    </header>
  );
}

export function AppShell({ health, children }: { health: BackendHealth; children: ReactNode }) {
  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <aside className="desktop"><Sidebar /></aside>
      <div className="workspace">
        <Header health={health} />
        <main id="main" tabIndex={-1}>{children}</main>
      </div>
    </>
  );
}
