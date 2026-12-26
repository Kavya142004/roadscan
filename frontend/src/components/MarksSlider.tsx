import { useState } from "react";

/** The same road twice on top of each other. The slider moves the border between them. */
export function MarksSlider() {
  const [border, setBorder] = useState(45);
  return (
    <div className="relative aspect-8/5 overflow-hidden rounded-card">
      <img
        src="/landing-result.jpg"
        alt="The same road with marked potholes and cracks"
        className="size-full object-cover"
      />
      <img
        src="/landing-photo.jpg"
        alt="A damaged road"
        className="absolute inset-0 size-full object-cover"
        style={{ clipPath: `inset(0 ${100 - border}% 0 0)` }}
      />
      <div
        className="absolute inset-y-0 w-1 -translate-x-1/2 bg-white"
        style={{ left: `${border}%` }}
      />
      <input
        type="range"
        min="0"
        max="100"
        value={border}
        onChange={(event) => setBorder(Number(event.target.value))}
        aria-label="Move between the photo and the marked damage"
        className="absolute inset-0 size-full cursor-ew-resize opacity-0"
      />
    </div>
  );
}
