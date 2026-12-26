# RoadScan: Hidden Road Hazard Intelligence using Computer Vision

Every pothole starts as a crack. RoadScan finds cracks and potholes in a normal photo, puts them on a map and watches
how they grow. The road office sees which places are dangerous now, and which ones will be dangerous soon.

![What the network sees](docs/screenshots/scan.png)

| Start page | Drive mode with a dashcam video | Hazard map |
| --- | --- | --- |
| ![Start page](docs/screenshots/start.png) | ![Drive mode with a dashcam video](docs/screenshots/drive.png) | ![Hazard map](docs/screenshots/map.png) |

## Features

- **Drive mode:** fix the phone behind the windscreen, or take a dashcam video with a GPS track (GPX). The network runs **in the browser**, looks at the road every two seconds and keeps the damaged places. The video never leaves the device.
- **Works without a connection:** found places wait on the device (IndexedDB) until you look at them and report them.
- **Photo check:** a U-Net marks every pixel of cracks and potholes and calculates a damage score from 0 to 100.
- **The place comes along:** from the GPS data in the photo, the position of the phone or a click on the map.
- **Photos of the same place belong together:** within 20 metres they become one hazard with a history.
- **Early warnings:** cracks that grow. The app says in about how many days the place will be dangerous.
- **Priority list:** damage, growth and the number of people who reported it. CSV work list for the repair teams.
- **Repair with proof:** a place is closed only when the network finds no damage on the new photo. Everybody who reported it gets a message.
- **Private photos:** only the owner and the road office can see them.
- **Map without a map server:** streets are a file of the app, shown with Leaflet.
- Roles for citizens, engineers and administrators, audit log, notifications, dark theme, layouts for phone, tablet, laptop and large screens. Installable as an app, with HTTPS in the home network and a QR code (needed for the camera of a phone).

## Machine learning results

A U-Net with a MobileNetV2 encoder (ImageNet weights, 2,107,443 weights in total) answers three questions for every pixel of
the photo: is it the lane, a crack, a pothole? A small second model answers first: is there a road in the photo at all?

| Data | Photos | Labels |
| --- | --- | --- |
| Highway photos of the Brazilian road authority DNIT | 1,778 for training | lane, cracks, potholes |
| Indian streets from a car (RDD2020: Delhi, Gurugram, Haryana) | 6,165 for training | boxes around cracks and potholes |
| Phone photos from many countries | 630 for training (3 changed copies of 210 photos) | potholes |

The test uses **three complete highways** (298 photos), 924 Indian photos from the end of the route and 60 phone photos that are not in the training.

**Is there a pothole in the photo?**

| Test | Potholes found | False alarms |
| --- | --- | --- |
| Highways (67 of 298 photos with a pothole) | **72%** | 17% |
| Phone photos (all with potholes) | **100%** | - |

**Indian streets, version 1 and version 2.** The same 924 photos:

| | Version 1, only Brazil | Version 2 |
| --- | --- | --- |
| Accepted as a road | 11% | **100%** |
| Potholes found | 87% | 71% |
| False alarms for potholes | 71% | **20%** |
| Cracks found | 72% | 73% |
| False alarms for cracks | 68% | **35%** |

Version 1 found more potholes only because it saw one in almost every photo: with 71% false alarms an answer has no value. Version 2 finds 71% and is wrong in 20% of the photos without a pothole.

**Learning from boxes.** The Indian photos have boxes and not drawn pixels. A box around a crack is mostly healthy road, so it cannot be the label. Instead: outside of all boxes there is no damage (a sure
label), in a pothole box an ellipse in the middle counts and the corners are ignored, and in a crack box the loss only wants that some pixels are marked, without saying which ones. This is called weak supervision. Outside of the boxes the 64 strongest pixels of each photo must say "no damage", because one wrong spot is already a false alarm. And each photo with a pothole counts on its own, otherwise a few large potholes hide the small ones far away.

**Pixel by pixel**

| Test | Overlap (IoU) | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| Lane | 95% | 97% | 98% | 98% |
| Potholes, highways | 24% | 39% | 38% | 38% |
| Potholes, phone photos | 63% | 78% | 77% | 77% |
| Cracks, highways | 29% | 50% | 41% | 45% |

Cracks are one or two pixels wide, so a line one pixel next to the right place counts as wrong. For the app the
amount of cracks is important: its correlation with the drawn cracks is **0.85**.

**Is there a road in the photo?** A logistic regression with 896 numbers that the encoder already has: 320 about things like cars and sky, 576 about the texture. Without the texture, puddles and gravel from close up were rejected. It learned with 3,543 photos
(roads, and photos of people, plants, rooms and so on from Open Images). In the test it accepts 99.8% of the road photos (97% of the 60 phone photos from close up, 98% in version 1) and rejects **96%** of
300 other photos (ROC AUC 0.999). Without it the network called almost every photo a pothole.

The limits (0.55, 0.4, 0.7 for lane, crack and pothole) were chosen with validation photos (other highways and other Indian routes), not with the test.

**Limits:** potholes that a car camera sees from far away are the weak point, as the table shows. Sand, shadows and repaired places in Indian streets still look like damage sometimes. The Indian photos show the region of Delhi in dry weather, no rain and no night.

## Technology

| Part | Used |
| --- | --- |
| Frontend | React 19, TypeScript, Tailwind CSS, TanStack Query, Vite |
| Backend | Python 3.13, Flask, SQLAlchemy 2, Alembic, Pydantic |
| Database | MySQL 8.4 |
| Machine learning | TensorFlow and Keras (training), ONNX Runtime (prediction), OpenCV, NumPy, Pandas |
| Browser AI | ONNX Runtime Web in a Web Worker, IndexedDB |
| Maps | Leaflet with a street file from OpenStreetMap, no map server |
| Testing | Pytest with a real MySQL, Vitest, Playwright |
| Delivery | Docker, Docker Compose, GitHub Actions |

## Architecture

```mermaid
flowchart LR
  V[Camera or video] --> O[Browser: the same U-Net in a Web Worker]
  O -->|damaged places wait in IndexedDB| B
  B[React and Leaflet] -->|photo and place| A[Flask routes]
  A --> E[EXIF: GPS of the photo]
  A --> U[U-Net: lane, cracks, potholes]
  U --> S[Score 0 to 100]
  S --> H[Same place within 20 m? Growth, priority]
  H --> D[(MySQL)]
  T[ml/ training scripts] -->|ONNX file| U
```

One request does everything: read the photo, find the place, ask the network, calculate the score and connect the
photo with a hazard. The network needs less than a tenth of a second on a CPU, so no job queue is necessary.

In the drive mode the browser downloads the same ONNX file and uses it itself. The server checks every reported photo again with the same network, so nobody can send wrong scores.

## Database

```mermaid
erDiagram
  USERS ||--o{ SCANS : takes
  HAZARDS |o--o{ SCANS : has
  HAZARDS ||--o{ HAZARD_EVENTS : has
  USERS ||--o{ NOTIFICATIONS : receives
  USERS ||--o{ REFRESH_TOKENS : has
  USERS ||--o{ AUDIT_LOGS : causes
```

## Run it

### With Docker (easiest)

```bash
cp .env.example .env
```

Fill in `JWT_SECRET`, `MYSQL_PASSWORD` and `DEMO_PASSWORD` in `.env`, then:

```bash
docker compose up --build -d
```

```bash
docker compose exec app python -m app.cli seed
```

Open http://localhost:8000. Demo accounts: `citizen@example.com` and `engineer@example.com` and `admin@example.com`.

### On a phone, tablet or another computer

1. Connect both devices to the same Wi-Fi and open **Settings** in the app.
2. Type the IP address of the computer (Windows: `ipconfig`, Linux: `hostname -I`) and scan the QR code with the phone.
3. The phone opens `https://<IP address>:8408`. The first time it warns about the certificate, because the
   computer made it itself: choose "Advanced" and continue.

The layout changes with the screen: a bar at the bottom on phones, a menu button on tablets, a fixed menu on laptops.
"Add to Home Screen" puts the app on the phone. A real installation with an offline copy needs a trusted certificate,
so it works on `localhost` and after a deployment. A browser test opens every page in five sizes, from 360 to 1920 pixels.
If the phone finds no page, allow port 8408 in the firewall of the computer.

### Without Docker

You need Python 3.13, Node 22 and MySQL 8. Create a database called `roadscan` and set
`DATABASE_URL` and `JWT_SECRET` in `.env`.

```bash
cd backend && python -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
```

```bash
alembic upgrade head && python -m app.cli seed && flask --app app.main run --port 8000 --debug
```

In a second terminal:

```bash
cd frontend && npm install && npm run dev
```

Open http://localhost:5173.

### Environment variables

| Name | Needed | Meaning |
| --- | --- | --- |
| `DATABASE_URL` | yes | MySQL address |
| `JWT_SECRET` | yes | At least 32 random characters |
| `ENVIRONMENT` | no | `production` turns on secure cookies (needs HTTPS) |
| `DEMO_PASSWORD` | no | Password for the demo accounts |

## Tests

```bash
cd backend && pytest
```

```bash
cd frontend && npm test
```

```bash
cd frontend && BASE_URL=http://localhost:8000 DEMO_PASSWORD=your-demo-password npm run e2e
```

`pytest` needs a MySQL server at `root:mysql@127.0.0.1:3306` (or set
`TEST_DATABASE_URL`). See [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) for the last results.

## API

Main routes (all start with `/api/v1`):

| Method and path | What |
| --- | --- |
| `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout` | Sessions |
| `POST /scans` | Check a photo, with or without a place |
| `GET /scans`, `GET, DELETE /scans/{id}` | Own photos |
| `GET /scans/{id}/photo`, `GET /scans/{id}/overlay` | The picture, plain or with marks |
| `GET /hazards?status=` | Places, most urgent first |
| `GET /hazards/{id}` | One place with photos and history |
| `PUT /hazards/{id}/status` | Plan a repair (road office) |
| `POST /hazards/{id}/repair` | Photo after the repair, checked by the network (road office) |
| `GET /hazards/report.csv` | Work list (road office) |
| `GET /dashboard`, `GET /model-card` | Totals and test results |
| `/admin/users`, `/admin/audit` | Administration |

## Train the model again

The trained model is in `backend/app/ml/artifacts`. To train again, install `tensorflow`, `tf2onnx` and `pandas`,
download the three data sets (addresses in `ml/prepare_photos.py`), and run in `backend/`:

```bash
python -m ml.prepare_photos <highway folder "Dataset"> <phone folder> <folder "India">
```

```bash
python -m ml.train_road
```

```bash
python -m ml.prepare_others <folder with photos without roads>
```

```bash
python -m ml.train_check
```

`python -m ml.prepare_examples <highway folder "Dataset">` makes the demo photos.
`python -m ml.prepare_drive <Indian photos>` makes the example video of the drive mode.

## Deploy and publish

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/GITHUB.md](docs/GITHUB.md). More about the
decisions is in [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md).

## License

MIT for the code. Highway photos: Cracks and Potholes in Road Images Dataset by Passos, Cassaniga, Fernandes, Medeiros and
Comunello (doi:10.17632/t576ydh9v8.4, MIT), photos by DNIT. Photos without roads (training only, not in this repository): Open Images, CC BY 2.0. Indian street photos (training, test and example video): RDD2020 by Deeksha Arya and others (doi:10.17632/5ty2wb6gvg.1, CC BY 4.0). Phone photos (training only): Farzad on Roboflow Universe, CC BY 4.0. Streets:
OpenStreetMap contributors, ODbL, from Overture Maps. MobileNetV2 start weights: Google, Apache 2.0.

**Careful with the phone photos:** the data set is published as CC BY 4.0, but some of its photos show watermarks of picture agencies, so the uploader probably did not own all rights. The photos are not in this repository. The trained network is for learning and for a portfolio. Before commercial use, it should be trained again without them.
