# SafeWatch

Pick what to watch, give it a video, photo or camera, and it counts, detects and saves alerts with a photo.

| Mode | Detects | Can check |
|---|---|---|
| Two-wheeler | motorcycle, bicycle, person | count, line crossing, no helmet, triple riding |
| Four-wheeler | car, bus, truck | count, line crossing |
| People | person | count, line crossing, crowd limit |
| Classroom | person, phone, laptop, book | head count, phone in use, crowd limit |
| Driver cabin | person, phone | phone in use |
| Everything | all of the above | all of the above |

Every check can be switched off. With none ticked it only draws boxes.

## Run

Python 3.10 or newer.

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux or Mac: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000. For a first try choose **Sample** under Source.

## How it works

1. YOLOv8 finds people and vehicles. ByteTrack gives each one a number that stays with it.
2. Each person is matched to the bike they sit on (`safewatch/rules.py`).
3. The helmet model runs on the frame. Only heads of matched riders are used.
4. An alert is saved after 8 of the last 12 checked frames agree, once per bike.
5. You mark alerts right or wrong, and the Alerts page shows how often each type was right.

| File | Job |
|---|---|
| `app.py` | pages and forms |
| `safewatch/modes.py` | what each mode offers |
| `safewatch/detector.py` | runs the models |
| `safewatch/rules.py` | decides what the boxes mean |
| `safewatch/runner.py` | background thread and live picture |
| `safewatch/db.py` | SQLite tables: sessions, counts, alerts |
| `train_helmet.py` | retrain the helmet model |

Tests: `pip install pytest`, then `python -m pytest`.

## Limits

- Helmets seen from behind are often misread. See [docs/results.md](docs/results.md).
- People standing right behind a bike can be counted as riders.
- If a vehicle leaves and comes back it is counted again.
- There is no login, so it listens on this computer only.
- Alerts are hints for a person to check, not proof. Tell people when a camera is in use.

## Credits

Based on [Helmet and Triples Detection](https://github.com/ryaneditraj/Helmet-and-Triples-Detection-using-Yolov5-and-Yolov8)
by Ryan Editraj, which also provides the helmet model. Changed in December 2026: new modes, tracking,
rider matching, alert confirmation, video and photo input, SQLite, review page and a new interface.

YOLOv8 is by [Ultralytics](https://github.com/ultralytics/ultralytics) (AGPL-3.0). Sample photos are from
[Helmet Detection and License Plate Recognition](https://universe.roboflow.com/fpt-university-9oa0t/helmet-detection-and-license-plate-recognition-zfenu)
by FPT University (CC BY 4.0). The Overpass font is under the SIL Open Font License.

License: AGPL-3.0, same as the original.
