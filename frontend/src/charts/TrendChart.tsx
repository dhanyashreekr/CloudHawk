import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

interface Props {
  title: string;
  data: Record<string, number | string | null>[];
  lines: { key: string; label: string; color: string }[];
  unit: string;
}

export default function TrendChart({ title, data, lines, unit }: Props) {
  return (
    <section className="rounded-xl border border-edge bg-panel p-5">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="font-semibold">{title}</h2>
        <div className="flex gap-3 text-xs text-mute">
          {lines.map((l) => (
            <span key={l.key} className="flex items-center gap-1.5">
              <span className="h-0.5 w-3" style={{ background: l.color }} />
              {l.label}
            </span>
          ))}
        </div>
      </div>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ left: -16, right: 8, top: 4 }}>
            <CartesianGrid stroke="#25304B" vertical={false} />
            <XAxis dataKey="time" stroke="#8893B0" fontSize={11} tickLine={false} minTickGap={48} />
            <YAxis stroke="#8893B0" fontSize={11} tickLine={false} axisLine={false} unit={unit} />
            <Tooltip
              contentStyle={{ background: "#0D1322", border: "1px solid #25304B", borderRadius: 8 }}
              labelStyle={{ color: "#8893B0" }}
            />
            {lines.map((l) => (
              <Line key={l.key} type="monotone" dataKey={l.key} name={l.label} stroke={l.color}
                strokeWidth={2} dot={false} isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
