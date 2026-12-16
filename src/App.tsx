import React from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider, useAuth } from "./contexts/AuthContext";
import Shell from "./components/Shell";
import Login from "./pages/Login";
import Live from "./pages/Live";
import People from "./pages/People";
import Attendance from "./pages/Attendance";
import Events from "./pages/Events";
import Settings from "./pages/Settings";
import Accounts from "./pages/Accounts";
import Audit from "./pages/Audit";
import { Role } from "./api/client";

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const { authenticated } = useAuth();
  return authenticated ? <>{children}</> : <Navigate to="/login" replace />;
}

/** Send the caller to the first page their access level allows. */
function Home() {
  const { hasRole } = useAuth();
  return <Navigate to={hasRole("admin") ? "/live" : "/attendance"} replace />;
}

/**
 * Guard a route by access level. This is a usability measure only: the backend
 * enforces every permission independently, so hiding a page is never the
 * security boundary.
 */
function RoleRoute({
  minimum,
  children,
}: {
  minimum: Role;
  children: React.ReactNode;
}) {
  const { hasRole } = useAuth();
  if (!hasRole(minimum)) return <Home />;
  return <>{children}</>;
}

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route
            element={
              <PrivateRoute>
                <Shell />
              </PrivateRoute>
            }
          >
            <Route path="/" element={<Home />} />
            <Route
              path="/live"
              element={
                <RoleRoute minimum="admin">
                  <Live />
                </RoleRoute>
              }
            />
            <Route
              path="/people"
              element={
                <RoleRoute minimum="admin">
                  <People />
                </RoleRoute>
              }
            />
            <Route path="/attendance" element={<Attendance />} />
            <Route
              path="/events"
              element={
                <RoleRoute minimum="admin">
                  <Events />
                </RoleRoute>
              }
            />
            <Route
              path="/settings"
              element={
                <RoleRoute minimum="admin">
                  <Settings />
                </RoleRoute>
              }
            />
            <Route
              path="/accounts"
              element={
                <RoleRoute minimum="admin">
                  <Accounts />
                </RoleRoute>
              }
            />
            <Route
              path="/audit"
              element={
                <RoleRoute minimum="admin">
                  <Audit />
                </RoleRoute>
              }
            />
          </Route>
          <Route path="*" element={<Home />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  );
}

export default App;
