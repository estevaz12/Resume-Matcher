import requests
import zipfile
import glob
import os
import time
import pandas as pd

API = "http://localhost:8000/api/v1/batch/upload_and_match"
RESUME_DIR = "test_resumes"
ZIP_FILE = "resumes.zip"
JOB_ID = "d2e9f2f9-f049-4974-9b83-379366373b93"  # replace with actual job_id

def log(msg):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}")

def make_zip():
    files = glob.glob(os.path.join(RESUME_DIR, "*.pdf")) + glob.glob(os.path.join(RESUME_DIR, "*.docx"))
    log(f"Found {len(files)} resumes in {RESUME_DIR}")
    with zipfile.ZipFile(ZIP_FILE, "w") as z:
        for i, path in enumerate(files, start=1):
            z.write(path, arcname=os.path.basename(path))
            log(f"Added {os.path.basename(path)} ({i}/{len(files)} remaining: {len(files)-i})")
    log(f"Created zip: {ZIP_FILE}")

def upload_and_match():
    log("Uploading zip and matching resumes...")
    with open(ZIP_FILE, "rb") as f:
        resp = requests.post(f"{API}?job_id={JOB_ID}", files={"file": f})
    resp.raise_for_status()
    log("Upload complete, received response")
    return resp.json()

def save_excel(results, filename="batch_results.xlsx"):
    log(f"Saving {len(results)} results to {filename}")
    df = pd.DataFrame(results)

    # Explicit column selection logic
    columns = ["filename", "resume_id", "name", "email", "phone",  "score"]
    # Fill missing columns with None if they don’t exist
    for col in columns:
        if col not in df.columns:
            df[col] = None

    df = df[columns]  # reorder and select only desired columns
    df.to_excel(filename, index=False)
    log("Excel export finished")

if __name__ == "__main__":
    log("Starting batch pipeline")
    make_zip()
    data = upload_and_match()
    save_excel(data["results"])
    log("Pipeline complete ✅")

