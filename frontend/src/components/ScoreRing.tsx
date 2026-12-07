export default function ScoreRing({ score, label }: { score: number; label: string }) {
  const r = 46, c = 2 * Math.PI * r;
  const color = score >= 80 ? "#F87171" : score >= 60 ? "#F87171" : score >= 30 ? "#FBBF24" : "#34D399";
  return (
    <svg width="112" height="112" viewBox="0 0 112 112" role="img" aria-label={`Risk score ${Math.round(score)} out of 100, ${label}`}>
      <circle cx="56" cy="56" r={r} fill="none" stroke="#25304B" strokeWidth="9" />
      <circle cx="56" cy="56" r={r} fill="none" stroke={color} strokeWidth="9" strokeLinecap="round"
        strokeDasharray={c} strokeDashoffset={c * (1 - Math.min(score, 100) / 100)} transform="rotate(-90 56 56)" />
      <text x="56" y="58" textAnchor="middle" fill="#E7EBF6" fontSize="24" fontWeight="600">{Math.round(score)}</text>
      <text x="56" y="76" textAnchor="middle" fill="#8893B0" fontSize="10">of 100</text>
    </svg>
  );
}
