import os
import gdown
import zipfile

# PASTE YOUR GOOGLE DRIVE FILE ID HERE
FILE_ID = "1k2XP0INH4pL4GC_sOPoNfwGFDM6LIgaM"  
DESTINATION = "ml_models.zip"

def download_and_extract():
    # Check if models already exist to prevent re-downloading on server restarts
    if os.path.exists("ml_models") and os.listdir("ml_models"):
        print("✅ Models already exist. Skipping download.")
        return

    print("⏳ Downloading models from Google Drive...")
    url = f"https://drive.google.com/uc?id={1k2XP0INH4pL4GC_sOPoNfwGFDM6LIgaM}"
    gdown.download(url, DESTINATION, quiet=False)

    print("📦 Extracting models...")
    with zipfile.ZipFile(DESTINATION, 'r') as zip_ref:
        zip_ref.extractall(".")
    
    os.remove(DESTINATION)
    print("✅ Models extracted successfully!")

if __name__ == "__main__":
    download_and_extract()