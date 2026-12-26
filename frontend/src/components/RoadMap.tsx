import { useQuery } from "@tanstack/react-query";
import L from "leaflet";
import { useEffect, useRef } from "react";
import { levelOf, levels, type Hazard } from "../lib/roads";
import { cx } from "./ui";

export type Place = { latitude: number; longitude: number };

const CENTER: L.LatLngTuple = [21.139, 79.08]; // Nagpur, the city of the demo data
const REPAIRED = "#2f9e58";

type Props = {
  hazards?: Hazard[];
  selected?: string | null;
  onSelect?: (id: string) => void;
  /** Places of a drive that are not reported yet. The map follows the newest one. */
  spots?: (Place & { score: number })[];
  /** With onPick a click on the map chooses a place. */
  picked?: Place | null;
  onPick?: (place: Place) => void;
  className?: string;
  label: string;
};

/** Streets come from a file of the app, so no map server learns where our users are. */
export function RoadMap(props: Props) {
  const { hazards, selected, onSelect, picked, onPick, spots, className } =
    props;
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map>(null);
  const markers = useRef<L.LayerGroup>(null);
  const streets = useQuery({
    queryKey: ["streets"],
    queryFn: async () => (await fetch("/streets.json")).json(),
    staleTime: Infinity,
  });

  useEffect(() => {
    const created = L.map(box.current!, { preferCanvas: true, minZoom: 11 });
    created.setView(CENTER, 15);
    created.attributionControl
      .setPrefix(false)
      .addAttribution("Streets: OpenStreetMap contributors, Overture Maps");
    L.control.scale({ imperial: false, position: "topright" }).addTo(created);
    created.createPane("streets").style.zIndex = "300";
    markers.current = L.layerGroup().addTo(created);
    map.current = created;
    return () => {
      map.current = null;
      created.remove();
    };
  }, []);

  useEffect(() => {
    if (!streets.data) return;
    const color = getComputedStyle(box.current!).color;
    const layer = L.geoJSON(streets.data, {
      pane: "streets",
      interactive: false,
      style: (street) => ({ color, weight: street!.properties.size * 1.9 }),
    }).addTo(map.current!);
    return () => {
      if (map.current) layer.remove(); // otherwise the map is already gone
    };
  }, [streets.data]);

  useEffect(() => {
    const layer = markers.current!;
    layer.clearLayers();
    // The most urgent places are drawn last, so they are on top.
    for (const hazard of [...(hazards ?? [])].reverse()) {
      const repaired = hazard.status === "repaired";
      L.circleMarker([hazard.latitude, hazard.longitude], {
        radius:
          (repaired ? 5 : 6 + hazard.priority / 14) +
          4 * Number(hazard.id === selected),
        color: hazard.id === selected ? "#000000" : "#ffffff",
        weight: hazard.id === selected ? 3 : 1.5,
        fillColor: repaired ? REPAIRED : levels[hazard.level].color,
        fillOpacity: 1,
      })
        .on("click", () => onSelect?.(hazard.id))
        .addTo(layer);
    }
    for (const spot of spots ?? [])
      L.circleMarker([spot.latitude, spot.longitude], {
        radius: 7,
        color: "#ffffff",
        weight: 1.5,
        fillColor: levels[levelOf(spot.score)].color,
        fillOpacity: 1,
      }).addTo(layer);
    if (picked)
      L.circleMarker([picked.latitude, picked.longitude], {
        radius: 10,
        color: "#1f6feb",
        weight: 4,
        fillColor: "#ffffff",
        fillOpacity: 1,
      }).addTo(layer);
  }, [hazards, selected, onSelect, picked, spots]);

  useEffect(() => {
    const target =
      picked ?? spots?.at(-1) ?? hazards?.find((h) => h.id === selected);
    if (target) map.current!.panTo([target.latitude, target.longitude]);
  }, [hazards, selected, picked, spots]);

  useEffect(() => {
    if (!onPick) return;
    const choose = (event: L.LeafletMouseEvent) => {
      const { lat, lng } = event.latlng.wrap();
      onPick({ latitude: lat, longitude: lng });
    };
    map.current!.on("click", choose);
    const current = map.current!;
    return () => {
      current.off("click", choose);
    };
  }, [onPick]);

  return (
    <div
      ref={box}
      role="application"
      aria-label={props.label}
      className={cx(
        "z-0 rounded-card border border-line bg-[#dededa]! text-white dark:bg-[#202527]! dark:text-[#454d51]",
        className,
      )}
    />
  );
}
