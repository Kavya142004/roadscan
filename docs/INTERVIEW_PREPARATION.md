# Resume and interview preparation

Read the code before you use this. If you cannot explain a line below in your own words, look at
the file that is named next to it.

## Resume entry

**RoadScan: Hidden Road Hazard Intelligence using Computer Vision** | Python, Flask, React, TypeScript, MySQL, TensorFlow/Keras, OpenCV, ONNX Runtime Web, Leaflet, Docker

- Trained a U-Net with MobileNetV2 encoder in Keras on 8,153 road photos from Brazil and India, using weak supervision for photos that only have boxes; on unseen Indian streets it finds 71% of the potholes, and false alarms fell from 71% to 20%.
- Built a drive mode that runs the network in the browser (ONNX Runtime Web, Web Worker) on a live camera or dashcam video with GPS track, and keeps findings offline in IndexedDB.
- Designed an early warning system that groups photos of the same place by GPS, measures how fast the damage grows and forecasts when it becomes dangerous.
- Developed a Flask, React and MySQL web app with Leaflet map, role-based access, photo-verified repairs and CSV work lists, covered by 72 automated tests.

## 60-second explanation

"RoadScan finds road damage before it is dangerous. A citizen takes a photo, and a neural network marks every pixel
that is a crack or a pothole. From that the app calculates a score. Photos of the same place are collected, so the road office
sees how fast the damage grows and when it will be dangerous. That is the hidden part: cracks that nobody reports yet. The
network is a U-Net with MobileNetV2, trained on photos from Brazil and India. It also runs in the browser: the phone
behind the windscreen looks at the road while you drive, and no video is sent. My first version knew only Brazil, and on Indian streets it was bad: 71% false alarms for
potholes. Now it is 20%, and 71% of the potholes are found. A repair is closed only with a new photo without damage. What I am careful about: sand and shadows can still look like damage, so an engineer always decides."

## Architecture in short

A photo goes to `scans.py`, the network answers in `ml/road.py`, and `services/hazards.py` decides to which place it
belongs and how urgent it is. The road office works with `hazards.py`.

## 20 questions and answers

1. **What is weak supervision?** Learning from labels that are less exact than the answer. I had boxes but needed pixels. Outside of the boxes I know that there is no damage. In a pothole box I use an ellipse and ignore the corners. In a crack box the loss only asks for some marked pixels.
2. **How do you run a network in the browser?** ONNX Runtime Web is WebAssembly. A Web Worker loads the same ONNX file that the server uses, so the page stays smooth while it calculates.
3. **How does a video get GPS places?** The GPX file has points with times. The first point belongs to the start of the video, and between two points I take a straight line.
4. **What is semantic segmentation?** The network gives a class for every pixel instead of one answer for the photo.
5. **Why U-Net?** The encoder makes the picture small and understands what it shows. The decoder makes it large again and gets the details of every size from the encoder, so thin lines survive.
6. **Why three sigmoid outputs and not softmax?** A pothole is inside the lane, so one pixel can have two answers.
7. **What is the Dice loss?** One minus two times the overlap divided by the sum of both areas. Cracks are only about 2% of the lane. With cross-entropy alone the answer “no crack anywhere” would look good.
8. **How do you train with missing labels?** Every photo has a flag that says which labels are known. The loss is multiplied by it, so unknown labels change nothing.
9. **Why do you split by highway?** The camera took a photo every five metres. With a random split almost the same picture would be in training and test.
10. **Why is the F1 of cracks only 45%?** Cracks are one or two pixels wide, and people draw them a little differently too. The amount of cracks is what the score needs, and its correlation is 0.85.
11. **How do you know that two photos show the same place?** The distance is at most 20 metres. A box in the SQL query uses the index, then Python calculates the exact distance. GPS of a phone is often 5 to 10 metres wrong.
12. **How do you read the place from a photo?** The EXIF data has degrees, minutes and seconds. I divide minutes by 60 and seconds by 3600, south and west are negative (`places.py`).
13. **How does the forecast work?** Points per day between the first and the newest photo, continued until 50 points. It needs at least a week between the photos.
14. **Can somebody close a place without repairing it?** With a photo of another road, yes. The audit log shows who did it. A check of the GPS data of the repair photo would be the next step.
15. **What went wrong in your project?** My first network had good numbers, but the deep layers of the encoder were dead: they gave the same output for every photo. I noticed it only because the check "is this a road" could not learn anything (AUC 0.5). The cause was a learning rate that was too high for the pretrained layers. Now I train in two stages and test for it.
16. **What does the app do with a photo of a cat?** It says that it sees no road. A logistic regression uses 896 numbers of the encoder, so this costs almost no time. Its limit comes from a cross-validation: 96% of the photos without a road have to be rejected.
17. **Why must a citizen not see photos of others?** They can show faces, number plates and where a person was.
18. **How does login work?** The server checks the Argon2 hash and returns a short access token (JWT) that stays in memory, plus a refresh token in an HttpOnly cookie. JavaScript cannot read that cookie, so an XSS bug cannot steal it (`api/auth.py`).
19. **What is refresh token rotation?** Every use returns a new refresh token, and the old one ends 30 seconds later. The 30 seconds are needed because a page can be reloaded before the new cookie arrives. Without them, a fast double reload signed the user out, which I found while testing.
20. **How do you stop a user from reading data of others?** Every query filters by owner. A foreign ID gives 404, not 403, so nobody learns that it exists. There are tests for this.

## Questions about devices

- **How does the app work on different devices?** One React app with responsive Tailwind classes. Phones get a bar at the bottom, tablets a menu button, laptops a fixed menu. `frontend/e2e/devices.spec.ts` opens every page in five sizes and fails when something is too wide.
- **What makes it installable?** A manifest with name and icons, and a service worker (`frontend/public/sw.js`) that keeps the files of the app. It never saves answers of the API, because they can hold personal data.
- **Why is there a Caddy container?** Browsers give the camera, the sensors and the service worker only to HTTPS or `localhost`. Caddy makes a certificate for the home network and passes the requests to the app.

## Challenges and solutions

| Challenge | Solution |
| --- | --- |
| On Indian streets the first network called almost every photo a pothole | Training with Indian photos, a new test with Indian routes, and the limits look at both countries |
| Indian photos have only boxes | Weak supervision: sure places count, unsure ones are ignored |
| The network drew a crack along the lower edge of almost every photo. It had found a shortcut: when a crop cuts through a box with a crack, the edge was a cheap place for the wanted pixels | I looked at the average answer of each picture row on validation photos. Now the edge does not count, and the strongest wrong pixels outside of the boxes cost extra |
| The deep layers of the encoder died in training, but the results still looked fine | Two-stage training with small steps, and a check in the training script |
| The network found a pothole in photos of faces and leaves | A second small model that first asks if there is a road |
| This check rejected puddles and gravel from close up | I looked at the rejected photos of a cross-validation. The model knew only things and no texture, so it now gets both |
| Cracks disappeared when the photos were made smaller | A small pixel counts as crack when a quarter of it is one, and the photos are 512 instead of 416 pixels wide |
| Potholes are rare | Half of the training parts are cut around a pothole, and Dice loss |
| One data set has all labels, the other one only potholes | Loss that ignores unknown labels |
| One epoch took four minutes on the CPU | The most expensive layer was the last one. A separable convolution needs a tenth of the work |
| An Indian data set looked perfect, but its photos had watermarks of picture agencies | Did not use it, because the free license cannot be true. Later I found such watermarks in the phone photos too, so the license section warns about commercial use |

## Possible improvements

- Photos in rain and at night.
- Check that the repair photo was taken at the same place.
- Blur faces and number plates before a photo is sent.
- Rain data for a better forecast.
