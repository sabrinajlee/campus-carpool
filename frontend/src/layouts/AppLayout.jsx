import { Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthContext.jsx";
import BottomNav from "../components/BottomNav.jsx";

// Pages inside this layout get the bottom nav, except while the user is onboarding
// (logged in with no phone yet): Car details and Basic information are onboarding
// steps then, and the nav would let them skip ahead (docs/frontend.md, "Onboarding").
export default function AppLayout() {
  const { user } = useAuth();
  const onboarding = Boolean(user) && !user.phone;

  if (onboarding) {
    return (
      <div className="app-shell">
        <Outlet />
      </div>
    );
  }

  return (
    <div className="app-shell app-shell--with-nav">
      <Outlet />
      <BottomNav />
    </div>
  );
}
