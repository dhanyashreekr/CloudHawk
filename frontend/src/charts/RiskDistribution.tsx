import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const COLORS: Record<string, string> = { LOW: "#34D399", MODERATE: "#FBBF24", HIGH: "#FB923C", CRITICAL: "#F87171", UNSCORED: "#8893B0" };

export default function RiskDistribution({ data }: { data: Record<string, number> }) {
  const rows = Object.entries(data).map(([level, count]) => ({ level: level === "UNSCORED" ? "No score" : level[0] + level.slice(1).toLowerCase(), key: level, count }));
  return (
    <section className="rounded-xl border border-edge bg-panel p-5">
      <h2 className="font-semibold">Risk distribution</h2>
      <p className="text-xs text-mute">Services by latest model risk level</p>
      <div className="mt-2 h-44">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ left: -24, right: 4, top: 8 }}>
            <XAxis dataKey="level" stroke="#8893B0" fontSize={11} tickLine={false} />
            <YAxis stroke="#8893B0" fontSize={11} tickLine={false} axisLine={false} allowDecimals={false} />
            <Tooltip cursor={{ fill: "#25304B55" }} contentStyle={{ background: "#0D1322", border: "1px solid #25304B", borderRadius: 8 }} />
            <Bar dataKey="count" name="Services" radius={[4, 4, 0, 0]} isAnimationActive={false}>
              {rows.map((r) => <Cell key={r.key} fill={COLORS[r.key]} />)}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
