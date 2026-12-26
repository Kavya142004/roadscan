# Project plan

**Problem.** Road offices hear about a road when it is already broken. Small cracks are cheap to close, but nobody reports them. Paper lists do not show which place becomes worse.

**Solution.** A phone photo is enough. A neural network measures the damage, and the app collects photos of the same place over time, warns early and checks the repair.

**Users.** Citizens who take photos, engineers of the road office who plan repairs, and an administrator who manages accounts.

## Functional requirements

1. Find cracks and potholes in a photo and measure them.
2. Show damaged places on a map, most urgent first.
3. Notice that a place becomes worse and say when it will be dangerous.
4. Close a place only with a photo of the repaired road.

## Non-functional requirements

- Test with highways that are not in the training.
- Photos are private.
- A clear answer when there is no road in the photo.
- Work without paid services or map servers.
- Security: Argon2 password hashes, short access tokens, rotating refresh cookies, rate limits, audit log. Data of other users answers 404.

## Segmentation instead of boxes

A box around a crack is mostly healthy road. With pixels the app can measure how much of the road is damaged, and this
number can be compared with the next photo.

## The damage score

`score = 250 x crack share + (25 + 750 x pothole share, if there is a pothole)`, at most 100. A pothole of any size is
already dangerous for a two-wheeler, so it starts at 25 points. From 50 on a place is called dangerous. The numbers are
my decision and easy to change in one function (`rate`).

## First new layers, then all layers

The encoder already knows shapes from ImageNet. If everything is trained at once with a high learning rate, the random decoder destroys this
knowledge in the first minutes. So the first stage trains only the decoder, and the second one everything with small steps. The training script also checks
that the deepest layer still gives different numbers for different photos.

## A pothole needs a minimum size

A few single pixels are not a pothole. Smaller spots were mostly false alarms, so the app ignores them.

## Growth and forecast

Growth is the difference between the first and the newest photo in points per 30 days. The forecast continues this line
until 50. Real roads break faster in the rain, so this is a reminder and not a promise.

## Why the network also runs in the browser

A drive of one hour gives 1,800 pictures. Sending all of them costs mobile data and shows every person on the street to the server. In the browser only the places that a person
reports leave the phone. The rules (`cut`, `rate`) exist twice, in Python and TypeScript. Both are tested with the same file of cases (`tests/road_cases.json`), so they cannot become different.

## Learning from three kinds of photos

Highway photos have all labels, phone photos have only potholes, Indian photos have boxes. The loss ignores the labels that are missing. Without
the phone photos the network would know only one camera.

## The repair needs proof

An engineer cannot close a place with a click. The network checks the new photo with the same rule as every report.

## Photos in MySQL

A photo is about 150 KB. In the database it is saved, deleted and backed up together with its data. For many thousand
photos I would use an object storage.

## Folder structure

```
backend/
  app/api/        Flask routes (scans.py and hazards.py are the main ones)
  app/ml/         road.py: ask the network, measure, score, draw
  app/services/   hazards.py (same place, growth, priority), places.py (GPS), photos.py
  app/data/       demo photos and places
  frontend/src/lib/  road.ts and road.worker.ts (network in the browser), track.ts (GPX), findings.ts (IndexedDB)
  ml/             preparation, training, examples
  app/api/        routes: check input and owner, call services
  app/db/         tables and database session
  app/core/       settings, security, errors, cache, logging
  alembic/        database migrations
  tests/
frontend/src/     pages, components, lib, test
frontend/e2e/     browser test
```
