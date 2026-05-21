import requests
import os

files = [
    "fieldlinealpha1.mat",
    "fieldlinebeta2.mat"
]

base_url = "https://github.com/fieldtrip/fieldtrip/raw/master/template/gradiometer/"
download_dir = r"C:\Users\hz3752\neurowaves-lab-documentation\pipeline\mne_pipelines\opm_general_pipelines"

for fname in files:
    url = base_url + fname
    path = os.path.join(download_dir, fname)
    print(f"Downloading {fname} from {url}...")
    try:
        r = requests.get(url)
        r.raise_for_status()
        with open(path, 'wb') as f:
            f.write(r.content)
        print(f"Saved to {path} ({len(r.content)} bytes)")
    except Exception as e:
        print(f"Failed to download {fname}: {e}")
