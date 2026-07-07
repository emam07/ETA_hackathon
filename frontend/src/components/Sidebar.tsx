import { LayoutDashboard, FileText, MessageSquare, ShieldCheck, CalendarClock } from "lucide-react";
import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/documents", label: "Documents", icon: FileText, end: false },
  { to: "/copilot", label: "AI Copilot", icon: MessageSquare, end: false },
  { to: "/compliance", label: "Compliance", icon: ShieldCheck, end: false },
  { to: "/schedule", label: "Schedule Risk", icon: CalendarClock, end: false },
];

export function Sidebar() {
  return (
    <aside className="flex h-screen w-64 shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground">
      <div className="flex items-center gap-2 px-5 py-5">
        <div className="flex h-9 w-9 items-center justify-center rounded-md bg-primary text-primary-foreground font-bold">
          EP
        </div>
        <div className="leading-tight">
          <div className="text-sm font-semibold">EPC-AI</div>
          <div className="text-xs text-sidebar-foreground/60">Project Intelligence</div>
        </div>
      </div>

      <nav className="flex-1 space-y-1 px-3 py-2">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                isActive
                  ? "bg-sidebar-accent text-sidebar-foreground"
                  : "text-sidebar-foreground/70 hover:bg-sidebar-accent/60 hover:text-sidebar-foreground"
              )
            }
          >
            <Icon className="h-4 w-4" />
            {label}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-sidebar-border px-5 py-4 text-xs text-sidebar-foreground/50">
        <div>DC Mumbai Phase 1</div>
        <div>Reliance Data Infrastructure</div>
      </div>
    </aside>
  );
}
