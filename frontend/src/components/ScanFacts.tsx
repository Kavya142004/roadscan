import { levels, percent, type Scan } from "../lib/roads";

/** The numbers behind the score. */
export function ScanFacts({ scan }: { scan: Scan }) {
  const { label, color } = levels[scan.level];
  return (
    <>
      <p className="text-sm text-muted">Damage score, 0 to 100</p>
      <p className="mt-1 flex items-baseline gap-3">
        <b className="text-6xl font-extrabold tabular-nums">{scan.score}</b>
        <span className="flex items-center gap-2 text-lg font-bold">
          <span
            className="size-3.5 rounded-full"
            style={{ background: color }}
          />
          {label}
        </span>
      </p>
      <dl className="mt-5 divide-y divide-line border-y border-line">
        {(
          [
            ["Potholes", scan.potholes],
            ["Road covered by potholes", percent(scan.pothole_share)],
            ["Road covered by cracks", percent(scan.crack_share)],
          ] as const
        ).map(([name, value]) => (
          <div key={name} className="flex justify-between gap-4 py-2.5">
            <dt className="text-muted">{name}</dt>
            <dd className="font-bold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      {scan.potholes > 0 && (
        <p className="mt-4 text-sm text-muted">
          Please look at the red marks yourself. Shadows and repaired places can
          look like a pothole.
        </p>
      )}
    </>
  );
}
