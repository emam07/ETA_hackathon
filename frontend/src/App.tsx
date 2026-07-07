import { Route, Routes } from "react-router-dom";
import { Sidebar } from "@/components/Sidebar";
import { Dashboard } from "@/pages/Dashboard";
import { Documents } from "@/pages/Documents";
import { Copilot } from "@/pages/Copilot";
import { Compliance } from "@/pages/Compliance";
import { Schedule } from "@/pages/Schedule";

export default function App() {
  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar />
      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-6xl px-8 py-8">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/documents" element={<Documents />} />
            <Route path="/copilot" element={<Copilot />} />
            <Route path="/compliance" element={<Compliance />} />
            <Route path="/schedule" element={<Schedule />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}
