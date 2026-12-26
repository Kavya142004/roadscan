import { Link } from "react-router-dom";
import { Brand } from "../components/Brand";
import { MarksSlider } from "../components/MarksSlider";
import { Legend } from "../components/Photo";
import { buttonClass, cx } from "../components/ui";
import { useAuth } from "../lib/auth";
import { levels } from "../lib/roads";

const steps = [
  {
    color: levels.low.color,
    title: "Early damage",
    text: "Thin cracks. Water gets in with the next rain, and nobody reports it because a driver does not feel it yet.",
  },
  {
    color: levels.medium.color,
    title: "Damaged",
    text: "Many cracks or the first small hole. The repair is still cheap.",
  },
  {
    color: levels.high.color,
    title: "Dangerous",
    text: "Large or many potholes. Two-wheelers fall, and the lane has to be closed for the repair.",
  },
];

export function LandingPage() {
  const { user } = useAuth();
  return (
    <div className="min-h-dvh bg-surface">
      <div className="bg-[#2c3134] text-[#f2f2ee]">
        <header className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-5 py-5">
          <Brand />
          <nav className="flex items-center gap-2">
            <Link
              to={user ? "/app" : "/login"}
              className="rounded-control px-4 py-2 font-semibold hover:bg-[#454c50]"
            >
              {user ? "Open dashboard" : "Sign in"}
            </Link>
          </nav>
        </header>
        <section className="mx-auto max-w-6xl px-5 pt-6 pb-14">
          <div className="flex flex-wrap items-end justify-between gap-x-12 gap-y-6">
            <h1 className="max-w-2xl text-5xl leading-[1.02] font-extrabold sm:text-7xl">
              See the pothole before it exists.
            </h1>
            <div className="max-w-sm">
              <p className="text-lg text-[#d6d9d6]">
                RoadScan finds cracks and potholes in a photo of the road and
                watches how they grow.
              </p>
              <Link
                to={user ? "/app/check" : "/register"}
                className={cx(
                  buttonClass("secondary"),
                  "mt-5 h-12 border-0 bg-white px-6 text-base text-[#1e2224] hover:bg-[#dcdeda]",
                )}
              >
                Check a road
              </Link>
            </div>
          </div>
          <div className="mt-10">
            <MarksSlider />
            <p className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm text-[#d6d9d6]">
              <Legend />
              <span>
                Move the line. This highway was not used for the training.
              </span>
            </p>
          </div>
        </section>
      </div>
      <main className="mx-auto max-w-6xl px-5 py-16">
        <section className="grid gap-x-14 gap-y-8 lg:grid-cols-[1fr_1.5fr]">
          <h2 className="text-4xl leading-tight font-bold">
            Every pothole was a crack first
          </h2>
          <ol className="divide-y divide-line border-y border-line">
            {steps.map(({ color, title, text }) => (
              <li key={title} className="flex gap-5 py-5">
                <span
                  className="mt-1.5 size-4 shrink-0 rounded-full"
                  style={{ background: color }}
                />
                <div>
                  <h3 className="text-lg font-bold">{title}</h3>
                  <p className="mt-1 max-w-prose text-muted">{text}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
        <section className="mt-20 grid gap-x-14 gap-y-10 md:grid-cols-2">
          <div>
            <h2 className="text-3xl font-bold">For people on the road</h2>
            <p className="mt-3 text-lg">
              Take a photo. The place comes from your phone or from a click on
              the map. Photos of the same place are collected, and you get a
              message when it is repaired.
            </p>
          </div>
          <div>
            <h2 className="text-3xl font-bold">For the road office</h2>
            <p className="mt-3 text-lg">
              A map with the most urgent places first, a list for the repair
              teams, and a check at the end: a place is closed only when the
              network finds no damage on the new photo.
            </p>
          </div>
        </section>
        <footer className="mt-20 border-t border-line pt-8 text-sm text-muted">
          <p className="max-w-prose">
            A student project, not an official service. Road photos: DNIT
            highways, collected by Passos and others (MIT). Phone photos for the
            training: Farzad on Roboflow Universe (CC BY 4.0). Streets:
            OpenStreetMap contributors (ODbL), Overture Maps.
          </p>
        </footer>
      </main>
    </div>
  );
}
