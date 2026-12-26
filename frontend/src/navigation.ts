import {
  Bell,
  Brain,
  Camera,
  Car,
  Images,
  LayoutDashboard,
  Map,
  ScrollText,
  Settings,
  Users,
  type LucideIcon,
} from "lucide-react";

export const roles = ["citizen", "engineer", "admin"];

type NavigationItem = {
  to: string;
  label: string;
  icon: LucideIcon;
  roles?: string[];
};

export const navigation: NavigationItem[] = [
  { to: "/app", label: "Dashboard", icon: LayoutDashboard },
  { to: "/app/check", label: "Check a road", icon: Camera },
  { to: "/app/drive", label: "Drive mode", icon: Car },
  { to: "/app/hazards", label: "Hazard map", icon: Map },
  { to: "/app/scans", label: "My photos", icon: Images },
  { to: "/app/model", label: "How good is it?", icon: Brain },
  { to: "/app/users", label: "Users", icon: Users, roles: ["admin"] },
  { to: "/app/audit", label: "Audit log", icon: ScrollText, roles: ["admin"] },
  { to: "/app/notifications", label: "Notifications", icon: Bell },
  { to: "/app/settings", label: "Settings", icon: Settings },
];
