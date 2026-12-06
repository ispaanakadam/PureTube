const platformTabs = document.querySelectorAll(".platform-tab");
const panelKicker = document.getElementById("panel-kicker");
const panelTitle = document.getElementById("panel-title");
const panelDesc = document.getElementById("panel-desc");
const panelBadges = document.getElementById("panel-badges");
const panelUrlHint = document.getElementById("panel-url-hint");

const analyzeForm = document.getElementById("analyze-form");
const urlInput = document.getElementById("url-input");
const pasteBtn = document.getElementById("paste-btn");
const analyzeBtn = document.getElementById("analyze-btn");
const analyzeSpinner = document.getElementById("analyze-spinner");
const errorBox = document.getElementById("error-box");

const resultSection = document.getElementById("result-section");
const mediaThumb = document.getElementById("media-thumb");
const mediaDuration = document.getElementById("media-duration");
const mediaTypePill = document.getElementById("media-type-pill");
const mediaTitle = document.getElementById("media-title");
const mediaUploader = document.getElementById("media-uploader");

const formatButtons = document.querySelectorAll(".toggle-btn");
const qualitySelect = document.getElementById("quality-select");
const downloadBtn = document.getElementById("download-btn");

const playlistContainer = document.getElementById("playlist-container");
const playlistCountText = document.getElementById("playlist-count-text");
const playlistItemsEl = document.getElementById("playlist-items");
const selectPpBtn = document.getElementById("select-pp-btn");
const selectAllBtn = document.getElementById("select-all-btn");
const deselectAllBtn = document.getElementById("deselect-all-btn");

const progressSection = document.getElementById("progress-section");
const progressStatus = document.getElementById("progress-status");
const progressTitle = document.getElementById("progress-title");
const progressPercent = document.getElementById("progress-percent");
const progressBar = document.getElementById("progress-bar");
const progressStats = document.getElementById("progress-stats");
const progressItemsCount = document.getElementById("progress-items-count");
const downloadReadyBox = document.getElementById("download-ready-box");
const manualDownloadLink = document.getElementById("manual-download-link");

const historySection = document.getElementById("history-section");
const historyList = document.getElementById("history-list");
const clearHistoryBtn = document.getElementById("clear-history-btn");

const PLATFORM_CONFIG = {
  youtube: {
    name: "YouTube",
    kicker: "YOUTUBE STÜDYOSU",
    title: "YouTube İndirme Paneli",
    desc: "Video, Shorts ve oynatma listelerini 4K MP4 veya 320kbps MP3 olarak indir.",
    placeholder: "YouTube video, Shorts veya oynatma listesi linkini yapıştır...",
    hint: "youtube.com/watch?v=... • youtu.be/... • youtube.com/shorts/...",
    badges: ["Video & Shorts", "Playlist (ZIP)", "MP4 / MP3"],
    accent: "#ff3b5c",
    accentHover: "#ff1f45",
    accentSoft: "rgba(255, 59, 92, 0.14)",
    regex: /^(?:https?:\/\/)?(www\.|m\.|music\.)?(youtube\.com|youtu\.be)\/.+/i,
  },
  tiktok: {
    name: "TikTok",
    kicker: "TIKTOK STÜDYOSU",
    title: "TikTok İndirme Paneli",
    desc: "TikTok videolarını filigransız HD MP4 veya orijinal MP3 ses olarak indir.",
    placeholder: "TikTok video linkini yapıştır (örn. tiktok.com/@kullanici/video/...)...",
    hint: "tiktok.com/@kullanici/video/... • vm.tiktok.com/... • vt.tiktok.com/...",
    badges: ["Filigransız MP4", "AAC Ses Senkronu", "Kısa Link Desteği"],
    accent: "#00e5ff",
    accentHover: "#00c4db",
    accentSoft: "rgba(0, 229, 255, 0.14)",
    regex: /^(?:https?:\/\/)?(www\.|m\.|vm\.|vt\.)?tiktok\.com\/.+/i,
  },
  instagram: {
    name: "Instagram",
    kicker: "INSTAGRAM STÜDYOSU",
    title: "Instagram İndirme Paneli",
    desc: "Instagram profillerini (PP + gönderiler), Reels videolarını, fotoğrafları ve karuselleri indir.",
    placeholder: "Instagram profil (@kullanici / link), Reels veya gönderi linkini yapıştır...",
    hint: "instagram.com/kullanici • @kullanici • instagram.com/reel/... • instagram.com/p/...",
    badges: ["Profil & PP", "Reels MP4", "Fotoğraf & Karusel"],
    accent: "#e1306c",
    accentHover: "#c9255c",
    accentSoft: "rgba(225, 48, 108, 0.14)",
    regex: /^(?:https?:\/\/)?(www\.|m\.)?(instagram\.com|instagr\.am)\/.+/i,
  },
  x: {
    name: "X (Twitter)",
    kicker: "X (TWITTER) STÜDYOSU",
    title: "X (Twitter) İndirme Paneli",
    desc: "X (Twitter) gönderilerindeki videoları HD MP4 veya MP3 olarak indir.",
    placeholder: "X (Twitter) gönderi linkini yapıştır (örn. x.com/kullanici/status/...)...",
    hint: "x.com/kullanici/status/... • twitter.com/kullanici/status/...",
    badges: ["HD MP4 Video", "MP3 Ses", "x.com & twitter.com"],
    accent: "#1d9bf0",
    accentHover: "#1483cf",
    accentSoft: "rgba(29, 155, 240, 0.14)",
    regex: /^(?:https?:\/\/)?(www\.|mobile\.)?(x\.com|twitter\.com)\/.+/i,
  },
};

let activePlatform = "youtube";
let currentInfo = null;
let currentFormat = "mp4";
let pollTimer = null;

const HISTORY_KEY = "puretube_history_v1";

function detectPlatformFromUrl(url) {
  const clean = url.trim();
  if (/^@[A-Za-z0-9._]{1,30}$/.test(clean)) return "instagram";
  for (const [key, cfg] of Object.entries(PLATFORM_CONFIG)) {
    if (cfg.regex.test(clean)) return key;
  }
  if (activePlatform === "instagram" && /^[A-Za-z0-9._]{1,30}$/.test(clean)) {
    return "instagram";
  }
  return null;
}

function selectPlatform(platformKey, clearUrl = false) {
  const cfg = PLATFORM_CONFIG[platformKey];
  if (!cfg) return;
  activePlatform = platformKey;
  document.body.dataset.platform = platformKey;

  platformTabs.forEach((tab) => {
    const isActive = tab.dataset.platform === platformKey;
    tab.classList.toggle("active", isActive);
    tab.setAttribute("aria-selected", isActive ? "true" : "false");
  });

  if (panelKicker) panelKicker.textContent = cfg.kicker;
  panelTitle.textContent = cfg.title;
  panelDesc.textContent = cfg.desc;
  urlInput.placeholder = cfg.placeholder;
  if (panelUrlHint) panelUrlHint.textContent = cfg.hint;

  panelBadges.innerHTML = "";
  cfg.badges.forEach((label) => {
    const span = document.createElement("span");
    span.className = "panel-chip";
    span.textContent = label;
    panelBadges.appendChild(span);
  });

  document.documentElement.style.setProperty("--accent", cfg.accent);
  document.documentElement.style.setProperty("--accent-hover", cfg.accentHover);
  document.documentElement.style.setProperty("--accent-soft", cfg.accentSoft);

  if (clearUrl) {
    urlInput.value = "";
    resultSection.classList.add("hidden");
    hideError();
  }
}

function showError(msg) {
  errorBox.textContent = msg;
  errorBox.classList.remove("hidden");
}

function hideError() {
  errorBox.classList.add("hidden");
  errorBox.textContent = "";
}

function setLoading(isLoading) {
  analyzeBtn.disabled = isLoading;
  analyzeSpinner.classList.toggle("hidden", !isLoading);
}

function proxyThumb(url) {
  if (!url) return "";
  if (url.includes("cdninstagram.com") || url.includes("fbcdn.net")) {
    return `/api/proxy-image?url=${encodeURIComponent(url)}`;
  }
  return url;
}

function formatQualityLabel(q, format) {
  if (format === "jpg") {
    return "Orijinal Kalite (JPG)";
  }
  if (format === "mp3") {
    return `${q} kbps MP3`;
  }
  if (q === "best") return "En İyi Kalite (Otomatik)";
  if (q === "2160") return "2160p (4K)";
  if (q === "1440") return "1440p (2K)";
  if (q === "1080") return "1080p (Full HD)";
  if (q === "720") return "720p (HD)";
  return `${q}p`;
}

function populateQualities() {
  qualitySelect.innerHTML = "";
  const options =
    currentFormat === "jpg"
      ? ["best"]
      : currentFormat === "mp3"
      ? ["320", "192", "128"]
      : (currentInfo?.qualities || ["best", "1080", "720", "480", "360"]);

  options.forEach((q) => {
    const opt = document.createElement("option");
    opt.value = q;
    opt.textContent = formatQualityLabel(q, currentFormat);
    qualitySelect.appendChild(opt);
  });

  if (currentFormat === "mp4" && options.includes("1080")) {
    qualitySelect.value = "1080";
  } else if (currentFormat === "mp3") {
    qualitySelect.value = "192";
  }
}

function updatePlaylistCount() {
  const checked = playlistItemsEl.querySelectorAll('input[type="checkbox"]:checked');
  const total = playlistItemsEl.querySelectorAll('input[type="checkbox"]').length;
  playlistCountText.textContent = `${checked.length} / ${total} video seçildi`;
  downloadBtn.disabled = checked.length === 0;
}

function renderPlaylist(entries) {
  playlistItemsEl.innerHTML = "";
  entries.forEach((entry) => {
    const label = document.createElement("label");
    label.className = "playlist-item";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = true;
    checkbox.value = entry.url;
    checkbox.addEventListener("change", updatePlaylistCount);

    const img = document.createElement("img");
    img.src = proxyThumb(entry.thumbnail);
    img.alt = entry.title;
    img.loading = "lazy";

    const infoDiv = document.createElement("div");
    infoDiv.className = "playlist-item-info";

    const titleDiv = document.createElement("div");
    titleDiv.className = "playlist-item-title";
    titleDiv.textContent = `${entry.index}. ${entry.title}`;

    const subDiv = document.createElement("div");
    subDiv.className = "playlist-item-sub";
    subDiv.textContent = entry.duration_text || "0:00";

    infoDiv.appendChild(titleDiv);
    infoDiv.appendChild(subDiv);
    label.appendChild(checkbox);
    label.appendChild(img);
    label.appendChild(infoDiv);
    playlistItemsEl.appendChild(label);
  });
  updatePlaylistCount();
}

function renderInfo(data) {
  currentInfo = data;
  const platformMap = {
    youtube: "YouTube",
    tiktok: "TikTok",
    instagram: "Instagram",
    x: "X",
  };
  const platformName = platformMap[data.platform] || "Video";

  const mp4Btn = document.querySelector('[data-format="mp4"]');
  const mp3Btn = document.querySelector('[data-format="mp3"]');
  const jpgBtn = document.getElementById("jpg-format-btn");

  mediaThumb.src = proxyThumb(data.thumbnail);
  mediaTitle.textContent = data.title || platformName;
  mediaUploader.textContent = data.uploader || platformName;

  const thumbWrap = mediaThumb.parentElement;
  if (thumbWrap) {
    const rawInputUrl = urlInput.value.trim().toLowerCase();
    const isVerticalVideo =
      data.platform === "tiktok" ||
      (data.platform === "instagram" && !data.is_profile && !data.is_image) ||
      rawInputUrl.includes("/shorts/");
    const isSquareMedia = Boolean(data.is_profile || data.is_image);
    thumbWrap.classList.toggle("vertical-media", isVerticalVideo && !isSquareMedia);
    thumbWrap.classList.toggle("square-media", isSquareMedia);
  }

  if (selectPpBtn) {
    selectPpBtn.classList.toggle("hidden", !(data.is_profile && data.is_playlist));
  }

  if (data.is_image) {
    mp4Btn.classList.add("hidden");
    mp3Btn.classList.add("hidden");
    jpgBtn.classList.remove("hidden");
    formatButtons.forEach((b) => b.classList.remove("active"));
    jpgBtn.classList.add("active");
    currentFormat = "jpg";
    mediaTypePill.textContent = data.is_profile
      ? `${platformName} • Profil Fotoğrafı`
      : `${platformName} • Fotoğraf`;
    mediaDuration.textContent = "JPG";
    playlistContainer.classList.add("hidden");
    playlistItemsEl.innerHTML = "";
    downloadBtn.disabled = false;
  } else {
    jpgBtn.classList.add("hidden");
    mp4Btn.classList.remove("hidden");
    mp3Btn.classList.remove("hidden");
    if (currentFormat === "jpg") {
      formatButtons.forEach((b) => b.classList.remove("active"));
      mp4Btn.classList.add("active");
      currentFormat = "mp4";
    }
    if (data.is_playlist) {
      mediaTypePill.textContent = data.is_profile
        ? `${platformName} • Profil Paketi • ${data.count} Öğe`
        : `${platformName} • Oynatma Listesi • ${data.count} Öğe`;
      mediaDuration.textContent = data.is_profile ? `Profil • ${data.count} öğe` : `${data.count} öğe`;
      playlistContainer.classList.remove("hidden");
      renderPlaylist(data.entries || []);
    } else {
      mediaTypePill.textContent = `${platformName} • Tekli Video`;
      mediaDuration.textContent = data.duration_text || "0:00";
      playlistContainer.classList.add("hidden");
      playlistItemsEl.innerHTML = "";
      downloadBtn.disabled = false;
    }
  }

  populateQualities();
  resultSection.classList.remove("hidden");
}

function formatSpeed(bytesPerSec) {
  if (!bytesPerSec || bytesPerSec <= 0) return "-";
  const mb = bytesPerSec / (1024 * 1024);
  if (mb >= 1) return `${mb.toFixed(2)} MB/s`;
  return `${(bytesPerSec / 1024).toFixed(0)} KB/s`;
}

function formatEta(seconds) {
  if (seconds === null || seconds === undefined || seconds < 0) return "-";
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return mins > 0 ? `${mins}d ${secs}s` : `${secs}s`;
}

function statusLabel(status) {
  switch (status) {
    case "queued":
      return "Sırada bekleniyor...";
    case "downloading":
      return "İndiriliyor...";
    case "processing":
      return "Ses/Video birleştiriliyor...";
    case "zipping":
      return "ZIP arşivi oluşturuluyor...";
    case "completed":
      return "İndirme tamamlandı!";
    case "error":
      return "Hata oluştu";
    default:
      return "İşleniyor...";
  }
}

function addHistory(title, format, quality) {
  const items = JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]");
  const platformName =
    PLATFORM_CONFIG[currentInfo?.platform || activePlatform]?.name || "Medya";
  items.unshift({
    platform: platformName,
    title,
    format: format.toUpperCase(),
    quality: format === "mp3" ? `${quality}kbps` : quality === "best" ? "En İyi" : `${quality}p`,
    time: new Date().toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" }),
  });
  localStorage.setItem(HISTORY_KEY, JSON.stringify(items.slice(0, 12)));
  renderHistory();
}

function renderHistory() {
  const items = JSON.parse(localStorage.getItem(HISTORY_KEY) || "[]");
  if (items.length === 0) {
    historySection.classList.add("hidden");
    return;
  }
  historySection.classList.remove("hidden");
  historyList.innerHTML = "";
  items.forEach((item) => {
    const li = document.createElement("li");
    li.className = "history-item";

    const spanTitle = document.createElement("span");
    spanTitle.className = "history-item-title";
    spanTitle.textContent = item.title;

    const spanBadge = document.createElement("span");
    spanBadge.className = "history-item-badge";
    spanBadge.textContent = `${item.platform ? item.platform + " • " : ""}${item.format} • ${item.quality} • ${item.time}`;

    li.appendChild(spanTitle);
    li.appendChild(spanBadge);
    historyList.appendChild(li);
  });
}

async function pollJob(jobId) {
  if (pollTimer) clearInterval(pollTimer);
  let completedTriggered = false;

  const check = async () => {
    try {
      const res = await fetch(`/api/status/${jobId}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Durum alınamadı.");

      progressStatus.textContent = statusLabel(data.status);
      progressTitle.textContent = data.current_title || currentInfo?.title || "";
      const pct = Math.max(0, Math.min(100, Number(data.progress || 0)));
      progressPercent.textContent = `${pct.toFixed(0)}%`;
      progressBar.style.width = `${pct}%`;

      progressStats.textContent = `Hız: ${formatSpeed(data.speed)} • Kalan: ${formatEta(data.eta)}`;
      progressItemsCount.textContent =
        data.total_items > 1 ? `${data.current_item} / ${data.total_items} video` : "";

      if (data.status === "completed") {
        if (completedTriggered) return;
        completedTriggered = true;
        clearInterval(pollTimer);
        pollTimer = null;
        downloadBtn.disabled = false;

        const fileUrl = `/api/file/${jobId}`;
        downloadReadyBox.classList.add("hidden");
        addHistory(currentInfo?.title || data.filename || "Video", currentFormat, qualitySelect.value);
        window.location.assign(fileUrl);
      } else if (data.status === "error") {
        clearInterval(pollTimer);
        pollTimer = null;
        downloadBtn.disabled = false;
        showError(data.error || "İndirme başarısız oldu.");
      }
    } catch (err) {
      clearInterval(pollTimer);
      pollTimer = null;
      downloadBtn.disabled = false;
      showError(err.message);
    }
  };

  await check();
  pollTimer = setInterval(check, 800);
}

platformTabs.forEach((tab) => {
  tab.addEventListener("click", () => {
    selectPlatform(tab.dataset.platform, true);
  });
});

urlInput.addEventListener("input", () => {
  const detected = detectPlatformFromUrl(urlInput.value.trim());
  if (detected && detected !== activePlatform) {
    selectPlatform(detected, false);
  }
});

pasteBtn.addEventListener("click", async () => {
  try {
    const text = window.NativeAndroid
      ? window.NativeAndroid.getClipboardText()
      : await navigator.clipboard.readText();
    if (text) {
      const trimmed = text.trim();
      urlInput.value = trimmed;
      const detected = detectPlatformFromUrl(trimmed);
      if (detected && detected !== activePlatform) {
        selectPlatform(detected, false);
      }
      urlInput.focus();
    }
  } catch {
    showError("Pano izni verilemedi, linki Ctrl+V ile yapıştırabilirsin.");
  }
});

formatButtons.forEach((btn) => {
  btn.addEventListener("click", () => {
    formatButtons.forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    currentFormat = btn.dataset.format;
    populateQualities();
  });
});

if (selectPpBtn) {
  selectPpBtn.addEventListener("click", () => {
    const checkboxes = playlistItemsEl.querySelectorAll('input[type="checkbox"]');
    checkboxes.forEach((cb, idx) => {
      cb.checked = idx === 0;
    });
    updatePlaylistCount();
  });
}

selectAllBtn.addEventListener("click", () => {
  playlistItemsEl.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
    cb.checked = true;
  });
  updatePlaylistCount();
});

deselectAllBtn.addEventListener("click", () => {
  playlistItemsEl.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
    cb.checked = false;
  });
  updatePlaylistCount();
});

analyzeForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  hideError();
  const url = urlInput.value.trim();
  if (!url) return;

  const detected = detectPlatformFromUrl(url);
  if (!detected) {
    showError(`Lütfen geçerli bir ${PLATFORM_CONFIG[activePlatform].name} bağlantısı girin.`);
    return;
  }
  if (detected !== activePlatform) {
    selectPlatform(detected, false);
  }

  setLoading(true);
  resultSection.classList.add("hidden");

  if (window.NativeAndroid) {
    window.NativeAndroid.analyzeUrl(url);
    return;
  }

  try {
    const res = await fetch("/api/info", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Video analiz edilemedi.");
    renderInfo(data);
  } catch (err) {
    showError(err.message);
  } finally {
    setLoading(false);
  }
});

downloadBtn.addEventListener("click", async () => {
  if (!currentInfo) return;
  hideError();

  let selectedUrls = null;
  if (currentInfo.is_playlist) {
    selectedUrls = Array.from(
      playlistItemsEl.querySelectorAll('input[type="checkbox"]:checked')
    ).map((cb) => cb.value);
    if (selectedUrls.length === 0) {
      showError("Lütfen en az bir video seç.");
      return;
    }
  }

  if (window.NativeAndroid) {
    downloadBtn.disabled = true;
    downloadReadyBox.classList.add("hidden");
    progressSection.classList.remove("hidden");
    progressBar.style.width = "0%";
    progressPercent.textContent = "0%";
    progressStatus.textContent = "İndirme başlatılıyor...";
    progressTitle.textContent = currentInfo.title || "";
    progressStats.textContent = "Kalan: -";
    progressItemsCount.textContent = "";

    window.NativeAndroid.startDownload(
      JSON.stringify({
        url: urlInput.value.trim(),
        format_type: currentFormat,
        quality: qualitySelect.value,
        selected_urls: selectedUrls,
        title: currentInfo.title || "video",
      })
    );
    return;
  }

  // Tekli fotoğraf (JPG) ise doğrudan hızlı indirme başlat
  const isSingleItem = !currentInfo.is_playlist || (selectedUrls && selectedUrls.length === 1);
  const singleTargetUrl = selectedUrls ? selectedUrls[0] : urlInput.value.trim();
  const isPhotoDownload = currentFormat === "jpg" || singleTargetUrl.endsWith("#ig_photo");

  if (isSingleItem && isPhotoDownload) {
    downloadBtn.disabled = true;
    const origText = downloadBtn.textContent;
    downloadBtn.textContent = "Hazırlanıyor...";

    try {
      const res = await fetch("/api/prepare-direct", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: singleTargetUrl,
          format_type: "jpg",
          quality: qualitySelect.value,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "İndirme başlatılamadı.");

      progressSection.classList.add("hidden");
      addHistory(currentInfo.title || "Fotoğraf", "jpg", qualitySelect.value);
      window.location.assign(data.stream_url);
    } catch (err) {
      showError(err.message);
    } finally {
      downloadBtn.disabled = false;
      downloadBtn.textContent = origText;
    }
    return;
  }

  // Video / Ses indirmelerinde tam dosya garantisi için yt-dlp + FFmpeg job kullan
  downloadBtn.disabled = true;
  downloadReadyBox.classList.add("hidden");
  progressSection.classList.remove("hidden");
  progressBar.style.width = "0%";
  progressPercent.textContent = "0%";
  progressStatus.textContent = "İndirme başlatılıyor...";
  progressTitle.textContent = currentInfo.title || "";

  try {
    const res = await fetch("/api/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: urlInput.value.trim(),
        format_type: currentFormat,
        quality: qualitySelect.value,
        selected_urls: selectedUrls,
        title: currentInfo.title,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "İndirme başlatılamadı.");
    await pollJob(data.job_id);
  } catch (err) {
    downloadBtn.disabled = false;
    showError(err.message);
  }
});

clearHistoryBtn.addEventListener("click", () => {
  localStorage.removeItem(HISTORY_KEY);
  renderHistory();
});

const nativeUpdateBtn = document.getElementById("native-update-btn");
if (window.NativeAndroid && nativeUpdateBtn) {
  nativeUpdateBtn.classList.remove("hidden");
  nativeUpdateBtn.addEventListener("click", () => {
    nativeUpdateBtn.disabled = true;
    nativeUpdateBtn.textContent = "Motor Güncelleniyor...";
    window.NativeAndroid.updateEngine();
  });
}

window.onNativeEngineUpdated = (msg) => {
  if (nativeUpdateBtn) {
    nativeUpdateBtn.disabled = false;
    nativeUpdateBtn.textContent = "İndirme Motorunu Güncelle (yt-dlp)";
  }
  alert(msg);
};

window.onNativeAnalyzeResult = (data) => {
  setLoading(false);
  renderInfo(data);
};

window.onNativeAnalyzeError = (msg) => {
  setLoading(false);
  showError(msg);
};

window.onNativeDownloadProgress = (data) => {
  progressSection.classList.remove("hidden");
  progressStatus.textContent = data.status_text || statusLabel(data.status);
  progressTitle.textContent = data.title || currentInfo?.title || "";
  const pct = Math.max(0, Math.min(100, Number(data.progress || 0)));
  progressPercent.textContent = `${pct.toFixed(0)}%`;
  progressBar.style.width = `${pct}%`;
  progressStats.textContent = data.meta_text || `Kalan: ${formatEta(data.eta)}`;
  progressItemsCount.textContent =
    data.total_items > 1 ? `${data.current_item} / ${data.total_items} öğe` : "";

  if (data.status === "completed") {
    downloadBtn.disabled = false;
    addHistory(currentInfo?.title || data.title || "Medya", currentFormat, qualitySelect.value);
  } else if (data.status === "error") {
    downloadBtn.disabled = false;
    if (data.error) showError(data.error);
  }
};

window.onNativeSharedUrl = (sharedUrl) => {
  if (!sharedUrl) return;
  urlInput.value = sharedUrl;
  const detected = detectPlatformFromUrl(sharedUrl);
  if (detected && detected !== activePlatform) {
    selectPlatform(detected, false);
  }
  analyzeForm.requestSubmit();
};

const layoutBtns = document.querySelectorAll(".layout-btn");
const LAYOUT_KEY = "puretube_layout_mode";

function applyLayoutMode(mode, notifyNative = false) {
  const resolved = mode === "vertical" ? "vertical" : "horizontal";
  document.body.dataset.layout = resolved;
  layoutBtns.forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.layoutMode === resolved);
  });
  localStorage.setItem(LAYOUT_KEY, resolved);
  if (notifyNative && window.NativeAndroid && window.NativeAndroid.setScreenOrientation) {
    window.NativeAndroid.setScreenOrientation(resolved);
  }
}

layoutBtns.forEach((btn) => {
  btn.addEventListener("click", () => {
    applyLayoutMode(btn.dataset.layoutMode, true);
  });
});

const savedLayout = localStorage.getItem(LAYOUT_KEY);
if (savedLayout) {
  applyLayoutMode(savedLayout, false);
} else {
  applyLayoutMode(window.innerWidth <= 720 ? "vertical" : "horizontal", false);
}

renderHistory();
