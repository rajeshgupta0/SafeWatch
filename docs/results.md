# Test results

Three road clips (about 2.5 minutes, camera above the road, riders seen from behind).
"Old" is the original `helmets.py` logic. Every alert was checked by eye.

| | Old | New, 0.60 | New, 0.70 (used) |
|---|---|---|---|
| Photos saved | 137 | 4 | 1 |
| Correct alerts | not counted | 1 | 0 |
| Wrong alerts | not counted | 3 | 1 |

12 road photos and 2 photos of people with no bike:

| | Result |
|---|---|
| No-helmet alerts | 4 raised, 4 correct |
| Triple riding alerts | 3 raised, 1 correct. In the other 2, people standing close behind the bike were counted |
| People with no bike | Old model: "Without Helmet" on both photos. New: no alert |

## What this means

- Pedestrians are no longer flagged, and one bike gives one alert instead of many photos.
- The helmet model is the weak part. It was trained mostly on other views, so from behind it
  mixes up helmets and hair. A stricter limit hides the mistakes but also misses real cases.
- The clips were also used to choose the limit, so these numbers are not an independent test.

## Not tested yet

Live webcam, phone detection on a real classroom or driver video, and night or rain footage.

## Next step

Label 300 or more photos from the camera angle you will really use, then run `train_helmet.py`.
