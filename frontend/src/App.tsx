import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import AdminPage from "./pages/AdminPage";
import ChatPage from "./pages/ChatPage";

function NavItem({ to, label }: { to: string; label: string }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) =>
        `px-4 py-2 rounded-md text-sm font-medium transition-colors ${
          isActive
            ? "bg-indigo-700 text-white"
            : "text-indigo-100 hover:bg-indigo-600"
        }`
      }
    >
      {label}
    </NavLink>
  );
}

export default function App() {
  return (
    <div className="min-h-screen flex flex-col">
      <header className="bg-indigo-800 shadow-sm">
        <div className="max-w-7xl mx-auto px-4 py-3 flex items-center gap-4">
          <span className="text-white font-bold text-lg tracking-tight mr-6">
            RAG Platform
          </span>
          <NavItem to="/admin" label="Admin" />
          <NavItem to="/chat" label="Chat" />
        </div>
      </header>

      <main className="flex-1">
        <Routes>
          <Route path="/" element={<Navigate to="/chat" replace />} />
          <Route path="/admin/*" element={<AdminPage />} />
          <Route path="/chat" element={<ChatPage />} />
        </Routes>
      </main>
    </div>
  );
}
