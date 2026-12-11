# PureTube — 4-in-1 Ad-Free Media Download Studio (Web & Android APK)

<p align="center">
  <strong>Download videos, audio, photos, carousels &amp; HD profile pictures from YouTube, TikTok, Instagram, and X (Twitter) — ad-free, watermark-free, and in original quality.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-0.115+-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/Android-Kotlin%20%2F%20API%2024+-3DDC84?style=for-the-badge&logo=android&logoColor=white" alt="Android" />
  <img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="MIT License" />
</p>

**PureTube** is a modern **FastAPI Web Studio** and **standalone serverless Android APK** built with `yt-dlp` and `FFmpeg`. It features a unified glassmorphic UI across both desktop/mobile browsers and the native Android app, with instant **EN / TR** language switching and **Horizontal / Vertical** layout modes.

---

## 📸 Screenshots

| YouTube Studio | Quality Selector |
| :---: | :---: |
| ![YouTube Studio](screenshots/youtube-studio.jpg) | ![YouTube Quality Selector](screenshots/youtube-quality.jpg) |

| TikTok Studio | Instagram Studio | X (Twitter) Studio |
| :---: | :---: | :---: |
| ![TikTok Studio](screenshots/tiktok-studio.jpg) | ![Instagram Studio](screenshots/instagram-studio.jpg) | ![X Studio](screenshots/x-studio.jpg) |

| Android App — YouTube | Android App — Instagram |
| :---: | :---: |
| <img src="screenshots/android-youtube.jpg" width="320" alt="Android YouTube Studio" /> | <img src="screenshots/android-instagram.jpg" width="320" alt="Android Instagram Studio" /> |

---

## ✨ Features

| Platform | Supported Content | Formats & Quality |
| :--- | :--- | :--- |
| **YouTube** | Videos, Shorts, Playlists (selective batch ZIP) | `4K / 2K / 1080p / 720p MP4 (H.264)` • `320/192/128 kbps MP3` • `ZIP` |
| **TikTok** | Watermark-free videos, short links (`vm.tiktok.com`, `vt.tiktok.com`) | `HD MP4 (AAC-LC Audio Sync)` • `MP3 Audio` |
| **Instagram** | **Full Profiles (`@username` + 1080p HD Profile Pic)**, Reels, Photos, Carousels | `1080x1080 HD Profile Pic (JPG)` • `Reels MP4` • `Carousel ZIP` |
| **X (Twitter)** | Video posts (`x.com` & `twitter.com`) | `HD MP4 Video` • `MP3 Audio` |

- **Dynamic Studio UI:** Each platform switches the entire ambient glow, accent palette, and studio header automatically upon tab click or link paste.
- **Horizontal & Vertical Modes:** Switch between desktop studio layout and mobile-first vertical layout (with 9:16 vertical thumbnails for TikTok/Reels/Shorts).
- **Bilingual UI (`EN | TR`):** English by default for international users, with 1-click Turkish (`TR`) switching in the top bar.
- **Universal Codec & A/V Sync:** Prefers H.264 (`avc1`) video and normalizes audio to `AAC-LC 44.1kHz` with `-avoid_negative_ts make_zero` and `+faststart` so downloads play smoothly on Windows, macOS, Android, iOS, and WhatsApp.
- **Standalone Android APK (`android/`):** Runs `yt-dlp` + `FFmpeg` directly on your phone with zero PC or server required, using the exact same UI bundled into the app.

---

## 🚀 Quick Start (PC & Mobile Web)

### 1. One-Click Launch (Windows)
Clone the repository and double-click **`start.bat`**:
- Automatically creates `.venv` and installs `requirements.txt` on first run.
- Prints both your local PC URL (`http://127.0.0.1:8000`) and your Wi-Fi IPv4 URL so you can open PureTube from your phone on the same network.

### 2. Manual Setup (Windows / macOS / Linux)
```bash
git clone https://github.com/ispaanakadam/PureTube.git
cd PureTube

python -m venv .venv
# Windows:
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# macOS / Linux:
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Then open **`http://127.0.0.1:8000`** in your browser.

---

## 📱 Android App (Standalone APK)

The Android app embeds `youtubedl-android` (`yt-dlp` + `FFmpeg`) and works completely offline from any PC server. Downloads are saved directly to **`Download/PureTube/`**.

1. **Pre-built APK:** Download `PureTube-Telefon.apk` (`arm64-v8a`, ~61 MB) from the **[Releases](https://github.com/ispaanakadam/PureTube/releases)** page.
2. **Build from Source:** Open `android/` in Android Studio (JDK 17 + Android SDK 34) or run:
   ```bash
   cd android
   ./gradlew assembleDebug      # Windows: gradlew.bat assembleDebug
   ```
   > `static/` web assets are automatically synced into `android/app/src/main/assets/web/` during Gradle's `preBuild` phase.

---

## 📁 Project Structure

```text
├── app/
│   └── main.py          # FastAPI backend, yt-dlp/FFmpeg pipeline, Instagram GraphQL HD PP
├── static/
│   ├── index.html       # 4-in-1 Studio UI (PWA-ready, EN/TR, Horizontal/Vertical)
│   ├── styles.css       # Dynamic glassmorphism theme system
│   ├── app.js           # Platform detection, i18n, playlist/profile/carousel UI
│   └── manifest.json    # Mobile Web (PWA) manifest
├── android/             # Standalone serverless Kotlin Android app
├── screenshots/         # UI showcase screenshots
├── requirements.txt     # Python dependencies
├── start.bat            # Auto-setup + one-click Windows launcher
└── LICENSE              # MIT License
```

---

## ⚠️ Disclaimer

This project is intended for **educational and personal use only**. Users are responsible for respecting copyright laws and the Terms of Service of YouTube, TikTok, Instagram, and X.

The FastAPI server is designed for **local/LAN usage** (no built-in authentication) — do not expose it directly to the public internet.
