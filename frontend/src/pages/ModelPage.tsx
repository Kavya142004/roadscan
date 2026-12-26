import { useQuery } from "@tanstack/react-query";
import { Legend } from "../components/Photo";
import { Card, PageHeader, QueryState, Stat } from "../components/ui";
import { api } from "../lib/api";
import { formatNumber } from "../lib/format";
import { percent } from "../lib/roads";

type Pixels = { iou: number; precision: number; recall: number; f1: number };
type Photos = {
  photos: number;
  with_pothole: number;
  found: number;
  false_alarms: number | null;
};
type Streets = { found: number; false_alarms: number };
type Results = {
  lane: Pixels;
  cracks: Pixels;
  crack_share_correlation: number;
  potholes: Pixels;
  potholes_phone: Pixels;
  photos: Photos;
  photos_phone: Photos;
  photos_india: Streets & { photos: number };
  cracks_india: Streets;
};
type ModelCard = {
  weights: number;
  training: { highway: number; phone: number; india: number };
  test: Results;
  check: {
    roads_accepted: number;
    others: number;
    others_rejected: number;
    india_accepted: number;
  };
  version_1: {
    photos_india: Streets;
    cracks_india: Streets;
    india_accepted: number;
  };
};

/** The same Indian test photos for the first network and for this one. */
function IndiaTable({ card }: { card: ModelCard }) {
  const { version_1: old, test, check } = card;
  const rows: [string, number, number][] = [
    [
      "Photos that the app accepts as a road",
      old.india_accepted,
      check.india_accepted,
    ],
    ["Potholes found", old.photos_india.found, test.photos_india.found],
    [
      "False alarms for potholes",
      old.photos_india.false_alarms,
      test.photos_india.false_alarms,
    ],
    ["Cracks found", old.cracks_india.found, test.cracks_india.found],
    [
      "False alarms for cracks",
      old.cracks_india.false_alarms,
      test.cracks_india.false_alarms,
    ],
  ];
  return (
    <Card title="Indian streets">
      <div className="overflow-x-auto">
        <table className="w-full min-w-md text-left tabular-nums">
          <thead className="text-sm text-muted">
            <tr>
              <th className="pb-2 font-normal">Test</th>
              <th className="pb-2 text-right font-normal">First network</th>
              <th className="pb-2 text-right font-normal">Now</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line border-t border-line">
            {rows.map(([name, before, now]) => (
              <tr key={name}>
                <td className="py-2.5 font-semibold">{name}</td>
                <td className="text-right text-muted">{percent(before, 0)}</td>
                <td className="text-right font-bold">{percent(now, 0)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 max-w-prose text-muted">
        {formatNumber(test.photos_india.photos)} photos from a car, from routes
        that were not in the training. The first network knew only Brazilian
        highways. Here people drew only boxes around the damage, so we count
        photos and not pixels.
      </p>
    </Card>
  );
}

export function ModelPage() {
  const card = useQuery({
    queryKey: ["model-card"],
    queryFn: () => api.get<ModelCard>("/model-card"),
    staleTime: Infinity,
  });
  return (
    <>
      <PageHeader
        title="How good is it?"
        subtitle="Tested on highways, Indian streets and phone photos that the network never saw in training."
      />
      <QueryState query={card}>
        {(data) => {
          const { test, training, weights, check } = data;
          const rows: [string, Pixels][] = [
            ["Lane", test.lane],
            ["Potholes, highway", test.potholes],
            ["Potholes, phone photos", test.potholes_phone],
            ["Cracks, highway", test.cracks],
          ];
          return (
            <div className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <Stat
                  label="Amount of cracks"
                  value={test.crack_share_correlation.toFixed(2)}
                  note="correlation with the drawn cracks, 1 is perfect"
                />
                <Stat
                  label="Highway photos with a pothole"
                  value={`${percent(test.photos.found, 0)} found`}
                  note={`${test.photos.with_pothole} of ${test.photos.photos} test photos have one`}
                />
                <Stat
                  label="Highway photos without a pothole"
                  value={`${percent(test.photos.false_alarms ?? 0, 0)} false alarms`}
                  note="the network sees one that is not there"
                />
                <Stat
                  label="Phone photos with a pothole"
                  value={`${percent(test.photos_phone.found, 0)} found`}
                  note={`${test.photos_phone.photos} test photos, all with potholes`}
                />
                <Stat
                  label="Photos without a road"
                  value={`${percent(check.others_rejected, 0)} noticed`}
                  note={`${check.others} photos of people, plants, rooms and other things`}
                />
              </div>
              <p className="max-w-prose text-lg">
                Best is a phone photo close to the pothole. From a car, potholes
                are small in the picture and look like shadows or repaired
                places, so some are missed. For cracks, trust the amount, not
                the exact line. That is why the app always shows the marks.
              </p>
              <Card title="Pixel by pixel">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-lg text-left tabular-nums">
                    <thead className="text-sm text-muted">
                      <tr>
                        <th className="pb-2 font-normal">Test</th>
                        <th className="pb-2 text-right font-normal">
                          Overlap (IoU)
                        </th>
                        <th className="pb-2 text-right font-normal">Right</th>
                        <th className="pb-2 text-right font-normal">Found</th>
                        <th className="pb-2 text-right font-normal">F1</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line border-t border-line">
                      {rows.map(([name, r]) => (
                        <tr key={name}>
                          <td className="py-2.5 font-semibold">{name}</td>
                          <td className="text-right">{percent(r.iou, 0)}</td>
                          <td className="text-right">
                            {percent(r.precision, 0)}
                          </td>
                          <td className="text-right">{percent(r.recall, 0)}</td>
                          <td className="text-right">{percent(r.f1, 0)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="mt-4 max-w-prose text-muted">
                  Cracks are often only one pixel wide. If the network draws the
                  line one pixel next to the right place, this counts as
                  completely wrong. For the app the amount of cracks is more
                  important.
                </p>
              </Card>
              <IndiaTable card={data} />
              <Card title="Three test photos, not chosen by result">
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <span className="text-muted">Drawn by a person</span>
                  <span className="text-muted">Drawn by the network</span>
                  {[1, 2, 3].flatMap((i) =>
                    ["truth", "answer"].map((kind) => (
                      <img
                        key={`${i}${kind}`}
                        src={`/test-${i}-${kind}.jpg`}
                        alt={`Test photo ${i}, ${kind === "truth" ? "drawn by a person" : "drawn by the network"}`}
                        className="w-full rounded-control"
                      />
                    )),
                  )}
                </div>
                <p className="mt-4 flex gap-5 text-sm">
                  <Legend />
                </p>
              </Card>
              <Card title="How it works">
                <p className="max-w-prose">
                  A U-Net with a MobileNetV2 encoder answers three questions for
                  every pixel: lane, crack, pothole? It has{" "}
                  {formatNumber(weights)} weights and learned from{" "}
                  {formatNumber(training.highway)} photos of Brazilian highways,{" "}
                  {formatNumber(training.india)} photos of Indian streets and{" "}
                  {formatNumber(training.phone)} phone photos. A small second
                  model first asks if there is a road at all. An engineer
                  decides, not the network.
                </p>
              </Card>
            </div>
          );
        }}
      </QueryState>
    </>
  );
}
