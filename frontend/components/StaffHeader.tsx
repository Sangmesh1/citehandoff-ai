import { LogOut, Settings } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { Session } from "@/lib/contracts";

type Props = {
  staff: Session;
  signOut: () => void;
};

export default function StaffHeader({ staff, signOut }: Props) {
  const path = usePathname();
  return (
    <header>
      <span className="account">
        <b title={staff.username}>{staff.display_name ?? staff.username}</b>
        <span>{staff.role === "admin" ? "Admin" : "Operator"}</span>
      </span>
      <Link className="settings-link" href="/settings/" prefetch={false} aria-label="Account settings"
        aria-current={path === "/settings/" || path === "/settings" ? "page" : undefined}>
        <Settings size={18} /><span>Settings</span>
      </Link>
      <button className="quiet" onClick={signOut}><LogOut size={17}/> Sign out</button>
    </header>
  );
}
