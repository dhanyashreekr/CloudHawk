import { useState } from "react";
import { poll } from "../services/live";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Info, Sparkles } from "lucide-react";
import { api } from "../services/api";
import ScoreRing from "../components/ScoreRing";
import TrendChart from "../charts/TrendChart";
import { riskLevel, timeAgo } from "../utils/status";
import type { AnalyzeResult, Contribution, Evaluation } from "../types/api";

export default function Predictions() {
  const latest = useQuery({ queryKey: ["pred-latest"], queryFn: api.predictionsLatest, refetchInterval: poll(10_000) });
  const services = useQuery({ queryKey: ["services"], queryFn: api.services });
  const model = useQuery({ queryKey: ["model-status"], queryFn: api.modelStatus });
  const evaluation = useQuery({ queryKey: ["evaluation"], queryFn: api.evaluation, retry: 0 });
  const [picked, setPicked] = useState<number | null>(null);

  const list = services.data ?? [];
  const id = picked ?? list[0]?.id ?? null;
  const current = latest.data?.find((p) => p.service_id === id);
  const history = useQuery({ queryKey: ["pred-history", id], queryFn: () => api.predictionHistory(id!), enabled: id !== null, refetchInterval: poll(10_000) });
  const analyze = useMutation({ mutationFn: () => api.analyze(id!) });
  const result: AnalyzeResult | undefined = analyze.data?.service_id === id ? analyze.data : undefined;

  const series = (history.data ?? []).map((p) => ({
    time: new Date(p.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
    risk: p.risk_score,
  }));
  const top: Contribution[] = result?.contributing_features ?? current?.contributing_features?.top ?? [];
  const shown = result ?? current;
  const level = shown ? riskLevel(shown.risk_score) : null;

  return (
    <div className="space-y-5">
      <div className="flex items-start gap-2 rounded-xl border border-edge bg-panel px-4 py-3 text-sm text-mute">
        <Info size={16} className="mt-0.5 shrink-0 text-blue" aria-hidden />
        <span>
          Risk scores are <b className="text-ink">model estimates</b> trained on <b className="text-ink">synthetic data</b>, not calibrated probabilities or guarantees.
          An anomaly means "unusual right now"; it is not a predicted failure, and neither is proof that a failure will happen.
        </span>
      </div>

      {list.length === 0 ? (
        <p className="rounded-xl border border-dashed border-edge bg-panel p-6 text-sm text-mute">No services yet.</p>
      ) : (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Service">
          {list.map((s) => (
            <button key={s.id} onClick={() => setPicked(s.id)} aria-pressed={s.id === id}
              className={`rounded-lg border px-3 py-1.5 text-sm ${s.id === id ? "border-blue bg-panel" : "border-edge text-mute hover:text-ink"}`}>
              {s.service_name}
            </button>
          ))}
        </div>
      )}

      {id !== null && (
        <div className="grid gap-5 lg:grid-cols-3">
          <section className="rounded-xl border border-edge bg-panel p-5">
            <h2 className="font-semibold">Current assessment</h2>
            {!shown ? (
              <p className="mt-3 text-sm text-mute">Collecting data. Predictions start after at least 5 samples (about a minute).</p>
            ) : (
              <>
                <div className="mt-4 flex items-center gap-4">
                  <ScoreRing score={shown.risk_score} label={level!.label} />
                  <div className="space-y-1.5 text-sm">
                    <div className={`text-lg font-semibold ${level!.color}`}>{level!.label} risk</div>
                    <div className={shown.anomaly_detected ? "text-warn" : "text-ok"}>{shown.anomaly_detected ? "Anomaly detected" : "No anomaly"}</div>
                    <div className={shown.predicted_failure ? "text-crit" : "text-mute"}>{shown.predicted_failure ? "Elevated failure risk flagged" : "No failure flagged"}</div>
                    <div className="text-xs text-mute">{result ? "On-demand analysis (not stored)" : `Updated ${timeAgo(current!.timestamp)}`}</div>
                  </div>
                </div>
                <p className="mt-4 text-sm">{shown.explanation}</p>
                <p className="mt-3 text-sm"><span className="text-mute">Suggested action: </span>{result?.suggested_action ?? current?.contributing_features?.suggested_action}</p>
              </>
            )}
            <button onClick={() => analyze.mutate()} disabled={analyze.isPending}
              className="mt-4 inline-flex items-center gap-2 rounded-lg border border-edge px-3 py-1.5 text-sm hover:border-blue disabled:opacity-50">
              <Sparkles size={14} aria-hidden /> {analyze.isPending ? "Analyzing…" : "Analyze now"}
            </button>
            {analyze.isError && <p role="alert" className="mt-2 text-sm text-crit">{(analyze.error as Error).message}</p>}
          </section>

          <div className="space-y-5 lg:col-span-2">
            <section className="rounded-xl border border-edge bg-panel p-5">
              <h2 className="font-semibold">Contributing metrics</h2>
              <p className="text-xs text-mute">Inputs that deviate most from normal. This is interpretation, not proof of cause.</p>
              {top.length === 0 ? <p className="mt-3 text-sm text-mute">Nothing to show yet.</p> : (
                <table className="mt-3 w-full text-left text-sm">
                  <thead className="text-mute"><tr><th className="py-1 font-medium">Metric</th><th className="font-medium">Now</th><th className="font-medium">Normal</th><th className="font-medium">Deviation</th></tr></thead>
                  <tbody>
                    {top.map((c) => (
                      <tr key={c.feature} className="border-t border-edge">
                        <td className="py-2">{c.label}</td><td>{c.value}{c.unit}</td><td className="text-mute">{c.normal_mean}{c.unit}</td>
                        <td className={Math.abs(c.deviation_sigma) >= 3 ? "text-warn" : "text-mute"}>{c.deviation_sigma > 0 ? "+" : ""}{c.deviation_sigma}σ</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
            {series.length > 1 && <TrendChart title="Risk score history" data={series} unit="" lines={[{ key: "risk", label: "Risk score", color: "#8B7BFF" }]} />}
          </div>
        </div>
      )}

      <section className="rounded-xl border border-edge bg-panel p-5">
        <h2 className="font-semibold">Model information</h2>
        {model.data && (
          <dl className="mt-3 grid gap-x-8 gap-y-1 text-sm md:grid-cols-2">
            {([["Version", model.data.model_version ?? "not loaded"], ["Anomaly model", model.data.anomaly_model], ["Risk model", model.data.risk_model],
              ["Horizon", model.data.horizon_description], ["Training data", model.data.data_source ?? "n/a"], ["Trained", model.data.trained_at ? new Date(model.data.trained_at).toLocaleString() : "n/a"]] as [string, string][]).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4"><dt className="text-mute">{k}</dt><dd className="text-right">{v}</dd></div>
            ))}
          </dl>
        )}
        {evaluation.data && <EvalTables e={evaluation.data} />}
      </section>
    </div>
  );
}

function EvalTables({ e }: { e: Evaluation }) {
  const rows = [["Anomaly detector", e.anomaly_detector], ["Failure-risk model", e.risk_model]] as const;
  return (
    <div className="mt-5 overflow-x-auto">
      <p className="mb-2 text-xs text-mute">Evaluation on held-out synthetic data. These numbers describe the synthetic test set, not real infrastructure.</p>
      <table className="w-full min-w-[480px] text-left text-sm">
        <thead className="text-mute"><tr><th className="py-1 font-medium">Model</th><th className="font-medium">Precision</th><th className="font-medium">Recall</th><th className="font-medium">F1</th><th className="font-medium">TP / FP / FN / TN</th></tr></thead>
        <tbody>
          {rows.map(([name, m]) => (
            <tr key={name} className="border-t border-edge">
              <td className="py-2">{name}</td><td>{m.metrics.precision.toFixed(2)}</td><td>{m.metrics.recall.toFixed(2)}</td><td>{m.metrics.f1.toFixed(2)}</td>
              <td className="text-mute">{m.metrics.confusion_matrix.tp} / {m.metrics.confusion_matrix.fp} / {m.metrics.confusion_matrix.fn} / {m.metrics.confusion_matrix.tn}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
