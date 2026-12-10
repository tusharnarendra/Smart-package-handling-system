# Smart Package Handling Transparency & Event History System

ME50005 Team 8. An Arduino Mega 2560 box logs lid, wall, tilt, shock and light events to a microSD card.
The Python code downloads the log over Bluetooth, finds events, scores the handling and grades the delivery A, B or C.

## Folders

- `logger_app/` : firmware (`firmware/PackageMonitorV2/`) and the desktop logger that talks to the board (Windows and macOS).
- `analysis/` : event extraction (`events.py`), scoring rules (`fusion.py`, `classify.py`), features and random forest
  (`features.py`, `evaluate.py`), report page (`report.py`), QR delivery website (`qr_service.py`).
- `analysis/dataset/` : the labelled and test runs used for training and checking (raw CSV logs).
- `analysis/models/` : the trained random forest and the tuned rule settings.

## Run (from this folder)

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
python -m analysis.evaluate                      # re-train, print cross-validated results, write analysis/RESULTS.md
python -m analysis.report analysis/dataset/rough1__RUN68.csv report.html   # grade one log
python -m analysis.qr_service serve --port 8000  # QR delivery website (add --serial <port> for a real box)
python -m analysis.test_pipeline                 # pipeline checks
```

Firmware: open `logger_app/firmware/PackageMonitorV2/PackageMonitorV2.ino` in the Arduino IDE and upload it to the Mega 2560.
Logger app: see `logger_app/README.md`.
