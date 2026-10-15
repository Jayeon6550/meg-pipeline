import time
from pathlib import Path
import mne

sd = Path(r"C:\Users\hz3752\vcp-derivatives\fs_subjects")
for attempt in range(1, 9):
    try:
        mne.datasets.fetch_fsaverage(subjects_dir=sd, verbose=True)
        print("fsaverage done")
        break
    except Exception as e:  # noqa: BLE001
        print(f"attempt {attempt} failed: {e}", flush=True)
        time.sleep(90)
else:
    raise SystemExit("fsaverage fetch failed after retries")
