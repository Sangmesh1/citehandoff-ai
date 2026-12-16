import { DashboardReports } from "@/components/EvaluationResults";

export const metadata = { title: "Dashboard" };

export default function DashboardPage() {
  return (
    <main className="dashboard reports">
      <h1>Dashboard</h1>
      <p>Review support quality on synthetic cases and track actual model usage.</p>
      <DashboardReports />
    </main>
  );
}
