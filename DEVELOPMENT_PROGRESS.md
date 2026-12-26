# Development progress

| Phase | Status |
| --- | --- |
| 1 Planning and architecture | Done |
| 2 Frontend | Done |
| 3 Backend | Done |
| 4 Database | Done |
| 5 Machine learning | Done |
| 6 Security and performance | Done |
| 7 Testing | Done |
| 8 Docker | Done. Online deployment: **not done**, needs your hosting account |
| 9 Documentation | Done. Publishing: `docs/GITHUB.md` |
| 10 Resume and interview | Done |

## Last test run

| Tests | Result |
| --- | --- |
| Backend (Pytest, MySQL 8.4) | 47 passed |
| Frontend (Vitest) | 19 passed |
| Browser (Playwright, against the Docker container) | 6 passed |
| Docker image | builds, container is healthy, migrations and seed work |

## Version 2: weak points and what was done

| Weak point | Change | Result |
| --- | --- | --- |
| The network knew only Brazilian highways | Training with 6,165 photos of Indian streets, weak supervision with boxes, larger pictures (416 x 672) | Indian streets: accepted as a road 11% to 100%, false pothole alarms 71% to 20% (found 87% to 71%, because the old network saw potholes almost everywhere); cracks: false alarms 68% to 35%, found 72% to 73% |
| No test with Indian photos | 924 test photos from routes that are not in the training | the first network looked good before this test and bad after it |
| Highways | same training | potholes found 58% to 72%, false alarms 17% to 17%, correlation of cracks 0.78 to 0.85 |
| Only single photos | Drive mode with camera or dashcam video, network in the browser, GPS track, offline list | browser test with a video on Docker |
| Only a website for a laptop | Layouts for phone, tablet and large screens, installable app, HTTPS in the home network with QR code (needed for the camera) | every page tested in five sizes |

## Known limits

- No password reset by email (needs a mail provider).
- About 29 of 100 potholes in photos of Indian streets from a car are missed. The app is a help for the road office and does not replace an inspection.
- Potholes from a car camera: 72% of the highway photos and 71% of the Indian photos are found, with 17% and 20% false alarms. Photos that a person takes of a pothole work better (100%). The demo photos show potholes only where the network is right.
- The Indian photos come from one region in dry weather. Rain, night and other cities were not tested.
- The score depends on the distance and angle of the camera. Two photos of a place should be taken from the same position.
- The forecast is a straight line and knows nothing about rain or traffic.
- Demo photos were not taken in Nagpur, and the growing places are made of different photos. The example video is a row of single test photos.
- The drive mode was tested with a video and with the camera of a test browser, not in a driving car. An old phone can need more than two seconds for a picture, then it looks less often.
- The street map is a part of Nagpur. Other cities need a new file.
- Depth cannot be measured in one photo.
- The GitHub Actions workflow had not run on GitHub yet when this was written. The linter, the tests and the Docker build were run by hand.

## Next step

Publish to GitHub and deploy (see `docs/GITHUB.md` and `docs/DEPLOYMENT.md`).
