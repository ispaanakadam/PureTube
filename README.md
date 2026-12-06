# PureTube — 4'ü 1 Arada Medya İndirme Stüdyosu (Web & Android APK)

**PureTube**, **YouTube**, **TikTok**, **Instagram** ve **X (Twitter)** içeriklerini reklamsız, filigransız ve orijinal kalitede indirmek için geliştirilmiş modern bir **FastAPI Web Stüdyosu** ve **bağımsız (sunucusuz) Android APK** projesidir.

---

## ✨ Öne Çıkan Özellikler

| Platform | Desteklenen İçerikler | Format & Kalite |
| :--- | :--- | :--- |
| **YouTube** | Tekil Video, Shorts, Oynatma Listesi (Playlist) | `4K / 2K / 1080p / 720p MP4 (H.264)` • `320/192/128 kbps MP3` • `Toplu ZIP` |
| **TikTok** | Filigransız Video, Kısa Linkler (`vm.tiktok.com`, `vt.tiktok.com`) | `HD MP4 (AAC-LC Ses Senkronlu)` • `MP3 Ses` |
| **Instagram** | **Profil Paketi (`@kullanici` / `1080p HD PP`)**, Reels, Fotoğraf, Çoklu Karusel | `1080x1080 HD Profil Fotoğrafı (JPG)` • `Reels MP4` • `Karusel ZIP` |
| **X (Twitter)** | Gönderi Videoları (`x.com` & `twitter.com`) | `HD MP4 Video` • `MP3 Ses` |

- **Dinamik Stüdyo Arayüzü:** Seçilen platforma veya yapıştırılan bağlantıya göre otomatik tema geçişi yapan 4 ayrı stüdyo paneli.
- **Kesintisiz Akış (Zero-Wait Streaming):** Tekil video ve fotoğraflar sunucuda bekletilmeden doğrudan tarayıcıya (`StreamingResponse` + `ffmpeg` pipe) aktarılır.
- **Evrensel Kodek & Ses Senkronizasyonu:** H.264 (`avc1`) video tercihi ve `AAC-LC 44.1kHz` + `make_zero` zaman damgası düzeltmesi ile tüm cihazlarda (mobil, PC, emülatör) sıfır ses kayması.
- **Sunucusuz Android APK (`android/`):** Bilgisayara ihtiyaç duymadan doğrudan telefon içinde çalışan yerleşik `yt-dlp` + `FFmpeg` motorlu yerel Android uygulaması.

---

## 🚀 Hızlı Başlangıç (PC & Mobil Web)

### 1. Tek Tıkla Başlatma (Windows)
Projeyi klonladıktan sonra sadece **`start.bat`** dosyasına çift tıklayın:
- İlk çalıştırmada `.venv` sanal ortamını ve `requirements.txt` paketlerini **otomatik** kurar.
- Hem bilgisayarınızdan (`http://127.0.0.1:8000`) hem de aynı Wi-Fi ağındaki telefonunuzdan erişebileceğiniz yerel IP adresini ekrana yazar.

### 2. Manuel Kurulum (Windows / macOS / Linux)
```bash
python -m venv .venv
# Windows:
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## 📱 Android APK Derleme (`android/`)

Android uygulaması sunucudan bağımsız olarak doğrudan telefon üzerinde çalışır (`youtubedl-android` + `ffmpeg`).

1. **GitHub Releases** sekmesinden cihazınıza uygun hazır derlenmiş APK dosyasını indirip kurabilir (`app-arm64-v8a-debug.apk` ~57 MB tüm güncel telefonlar için, `app-x86_64-debug.apk` ~60 MB PC emülatörleri için) veya
2. Kaynak koddan derlemek için `android/` klasörünü **Android Studio** ile açıp (JDK 17 + Android SDK 34):
   ```bash
   cd android
   ./gradlew assembleDebug      # Windows: gradlew.bat assembleDebug
   ```
   komutuyla `android/app/build/outputs/apk/debug/` altında mimari bazlı (`arm64-v8a`, `armeabi-v7a`, `x86_64`) optimize APK çıktılarını üretebilirsiniz.
   > Web arayüzü (`static/`) derleme sırasında otomatik olarak APK içine kopyalanır; site ve uygulama aynı arayüzü kullanır.

---

## 📁 Proje Yapısı

```text
├── app/
│   └── main.py          # FastAPI arka uç, akış (stream), Instagram GraphQL HD PP & yt-dlp motoru
├── static/
│   ├── index.html       # 4'ü 1 arada stüdyo arayüzü (PWA destekli)
│   ├── styles.css       # Platform bazlı dinamik cam (glassmorphism) tasarım sistemi
│   ├── app.js           # Otomatik platform algılama, profil/karusel/playlist yönetimi
│   └── manifest.json    # Mobil Web (PWA) yapılandırması
├── android/             # Bağımsız (sunucusuz) yerel Kotlin Android uygulaması
├── requirements.txt     # Python bağımlılıkları (FastAPI, Uvicorn, yt-dlp, imageio-ffmpeg)
└── start.bat            # Otomatik kurulum + tek tıkla başlatıcı
```

---

## ⚠️ Yasal Uyarı

Bu proje yalnızca **eğitim ve kişisel kullanım** amaçlıdır. İndirdiğiniz içeriklerin telif hakları sahiplerine aittir; yalnızca indirme hakkına sahip olduğunuz içerikleri indirin. YouTube, TikTok, Instagram ve X kullanım koşulları içerik indirmeyi kısıtlayabilir — sorumluluk kullanıcıya aittir.

Sunucu yerel ağ kullanımı için tasarlanmıştır (kimlik doğrulama yoktur); internete açık bir sunucuda yayınlamayın.
