from __future__ import annotations

import asyncio
import html
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Iterator

import imageio_ffmpeg
import yt_dlp
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
DOWNLOAD_ROOT = BASE_DIR / "downloads"
DOWNLOAD_ROOT.mkdir(parents=True, exist_ok=True)

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
JOB_TTL_SECONDS = 3600

app = FastAPI(title="PureTube — Reklamsız Medya İndirici", version="1.1.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

executor = ThreadPoolExecutor(max_workers=8)
jobs_lock = threading.Lock()
jobs: dict[str, dict[str, Any]] = {}
direct_tokens: dict[str, dict[str, Any]] = {}


class InfoRequest(BaseModel):
    url: str = Field(..., min_length=2, max_length=2048)


class DownloadRequest(BaseModel):
    url: str = Field(..., min_length=2, max_length=2048)
    format_type: str = Field("mp4", pattern="^(mp4|mp3|jpg)$")
    quality: str = Field("1080", pattern=r"^(best|\d{3,4})$")
    selected_urls: list[str] | None = None
    title: str | None = None


_IG_RESERVED_PATHS = {
    "p",
    "reel",
    "reels",
    "tv",
    "stories",
    "explore",
    "accounts",
    "direct",
    "about",
    "legal",
    "developer",
    "graphql",
    "api",
    "share",
}


def _normalize_input_url(raw: str) -> str:
    clean = raw.strip()
    if re.match(r"^@?[A-Za-z0-9._]{1,30}$", clean):
        uname = clean.lstrip("@")
        return f"https://www.instagram.com/{uname}/"
    if re.match(
        r"^(?:www\.|m\.|music\.|vm\.|vt\.|mobile\.)?(?:youtube\.com|youtu\.be|tiktok\.com|instagram\.com|instagr\.am|x\.com|twitter\.com)/.+",
        clean,
        re.IGNORECASE,
    ):
        return f"https://{clean}"
    return clean


def _extract_instagram_profile_username(url: str) -> str | None:
    clean = _normalize_input_url(url)
    m = re.match(
        r"^https?://(?:www\.|m\.)?(?:instagram\.com|instagr\.am)/([A-Za-z0-9._]{1,30})/?(?:\?.*)?$",
        clean,
        re.IGNORECASE,
    )
    if not m:
        return None
    uname = m.group(1)
    if uname.lower() in _IG_RESERVED_PATHS:
        return None
    return uname


def _detect_platform(url: str) -> str | None:
    clean = _normalize_input_url(url)
    if re.match(
        r"^https?://(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/.+",
        clean,
        re.IGNORECASE,
    ):
        return "youtube"
    if re.match(
        r"^https?://(www\.|m\.|vm\.|vt\.)?tiktok\.com/.+",
        clean,
        re.IGNORECASE,
    ):
        return "tiktok"
    if re.match(
        r"^https?://(www\.|m\.)?(instagram\.com|instagr\.am)/.+",
        clean,
        re.IGNORECASE,
    ):
        return "instagram"
    if re.match(
        r"^https?://[^\s/]*\.(cdninstagram\.com|fbcdn\.net)/.+",
        clean,
        re.IGNORECASE,
    ):
        return "instagram"
    if re.match(
        r"^https?://(www\.|mobile\.)?(x\.com|twitter\.com)/.+",
        clean,
        re.IGNORECASE,
    ):
        return "x"
    return None


def _platform_label(platform: str) -> str:
    return {
        "youtube": "YouTube",
        "tiktok": "TikTok",
        "instagram": "Instagram",
        "x": "X",
    }.get(platform, "Video")


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip()
    return cleaned[:140] or "video"


def _cleanup_old_jobs() -> None:
    now = time.time()
    expired_ids: list[str] = []
    with jobs_lock:
        for job_id, job in jobs.items():
            if now - job.get("created_at", now) > JOB_TTL_SECONDS:
                expired_ids.append(job_id)
        for job_id in expired_ids:
            job = jobs.pop(job_id, None)
            if job and job.get("job_dir"):
                shutil.rmtree(job["job_dir"], ignore_errors=True)


def _format_duration(seconds: int | float | None) -> str:
    if not seconds:
        return "0:00"
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


_IG_BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"


def _extract_instagram_embed_fallback(url: str) -> dict[str, Any] | None:
    m = re.search(r"/(?:p|reels?|tv)/([^/?#&]+)", url)
    if not m:
        return None
    shortcode = m.group(1)
    embed_url = f"https://www.instagram.com/p/{shortcode}/embed/captioned/"
    req = urllib.request.Request(
        embed_url,
        headers={
            "User-Agent": _IG_BROWSER_UA,
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except Exception:
        return None

    imgs = re.findall(r'EmbeddedMediaImage[^>]+src="([^"]+)"', body)
    if not imgs:
        return None
    img_url = html.unescape(imgs[0])

    user_match = re.search(r'class="UsernameText">([^<]+)<', body)
    uploader = html.unescape(user_match.group(1).strip()) if user_match else "Instagram"

    return {
        "platform": "instagram",
        "is_playlist": False,
        "is_image": True,
        "id": shortcode,
        "title": f"Instagram Fotoğrafı ({shortcode})",
        "uploader": uploader,
        "duration": None,
        "duration_text": "Fotoğraf",
        "thumbnail": img_url,
        "image_url": img_url,
        "view_count": None,
        "qualities": ["best"],
    }


def _format_compact_number(n: int | None) -> str:
    if n is None:
        return ""
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}B"
    return str(n)


def _fetch_instagram_hd_profile_info(
    username: str, owner_id: str, lsd: str, csrf: str
) -> dict[str, Any]:
    if not owner_id:
        return {}
    variables = {
        "enable_integrity_filters": True,
        "id": str(owner_id),
        "render_surface": "PROFILE",
        "__relay_internal__pv__PolarisCannesGuardianExperienceEnabledrelayprovider": False,
        "__relay_internal__pv__PolarisCASB976ProfileEnabledrelayprovider": False,
        "__relay_internal__pv__PolarisProfileInformTreatmentBannerEnabledrelayprovider": False,
        "__relay_internal__pv__PolarisWebSchoolsEnabledrelayprovider": False,
        "__relay_internal__pv__PolarisProfileRingsGradientEnabledrelayprovider": False,
        "__relay_internal__pv__PolarisRepostsConsumptionEnabledrelayprovider": False,
        "__relay_internal__pv__PolarisShortDramaEnabledrelayprovider": False,
    }
    data = urllib.parse.urlencode(
        {
            "av": "0",
            "__d": "www",
            "__user": "0",
            "__a": "1",
            "__req": "1",
            "__comet_req": "7",
            "lsd": lsd or "AVqbxe3J_YA",
            "fb_api_caller_class": "RelayModern",
            "fb_api_req_friendly_name": "PolarisProfilePageContentQuery",
            "variables": json.dumps(variables, separators=(",", ":")),
            "server_timestamps": "true",
            "doc_id": "40158838120366999",
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "https://www.instagram.com/graphql/query",
        data=data,
        headers={
            "User-Agent": _IG_BROWSER_UA,
            "Content-Type": "application/x-www-form-urlencoded",
            "X-IG-App-ID": "936619743392459",
            "X-FB-LSD": lsd or "AVqbxe3J_YA",
            "X-CSRFToken": csrf,
            "X-FB-Friendly-Name": "PolarisProfilePageContentQuery",
            "X-ASBD-ID": "359341",
            "X-IG-WWW-Claim": "0",
            "Referer": f"https://www.instagram.com/{username}/",
            "Origin": "https://www.instagram.com",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            res = json.loads(resp.read().decode("utf-8", errors="replace"))
            return (res.get("data") or {}).get("user") or {}
    except Exception:
        return {}


def _extract_instagram_profile_sync(username: str) -> dict[str, Any]:
    clean_user = username.strip().lstrip("@")
    embed_url = f"https://www.instagram.com/{clean_user}/embed/"
    req = urllib.request.Request(
        embed_url,
        headers={
            "User-Agent": _IG_BROWSER_UA,
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    body = ""
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except Exception:
        body = ""

    lsd_m = re.search(r'"LSD",\s*\[\],\s*\{"token"\s*:\s*"([^"]+)"', body)
    lsd = lsd_m.group(1) if lsd_m else "AVqbxe3J_YA"
    csrf_m = re.search(r'"csrf_token"\s*:\s*"([^"]+)"', body)
    csrf = csrf_m.group(1) if csrf_m else ""

    ctx: dict[str, Any] = {}
    m = re.search(r'"contextJSON"\s*:\s*("(?:\\.|[^"\\])*")', body)
    if m:
        try:
            raw_json = json.loads(m.group(1))
            parsed = json.loads(raw_json)
            ctx = parsed.get("context") or {}
        except Exception:
            ctx = {}

    owner_id = str(ctx.get("owner_id") or "")
    profile_pic_url = ctx.get("profile_pic_url") or ""
    full_name = ctx.get("full_name") or clean_user
    uname = ctx.get("username") or clean_user
    followers = ctx.get("followers_count")
    posts_count = ctx.get("posts_count")

    if not owner_id or not profile_pic_url:
        # Fallback to public profile HTML for owner_id / og:image
        prof_req = urllib.request.Request(
            f"https://www.instagram.com/{clean_user}/",
            headers={
                "User-Agent": _IG_BROWSER_UA,
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        try:
            with urllib.request.urlopen(prof_req, timeout=12) as resp:
                prof_html = resp.read().decode("utf-8", errors="replace")
            if not owner_id:
                uid_m = re.search(r'"profile_id"\s*:\s*"(\d+)"', prof_html) or re.search(
                    r'"props":\{"id":"(\d+)"', prof_html
                )
                if uid_m:
                    owner_id = uid_m.group(1)
            if not lsd or lsd == "AVqbxe3J_YA":
                lsd_m2 = re.search(
                    r'"LSD",\s*\[\],\s*\{"token"\s*:\s*"([^"]+)"', prof_html
                )
                if lsd_m2:
                    lsd = lsd_m2.group(1)
            og_img = re.search(r'property="og:image"\s+content="([^"]+)"', prof_html)
            if og_img and not profile_pic_url:
                profile_pic_url = html.unescape(og_img.group(1))
            og_title = re.search(r'property="og:title"\s+content="([^"]+)"', prof_html)
            if og_title:
                title_txt = html.unescape(og_title.group(1))
                name_part = title_txt.split("(")[0].strip()
                if name_part:
                    full_name = name_part
        except Exception:
            pass

    # Upgrade 150x150 thumbnail to full 1080x1080 HD profile picture via GraphQL
    gql_user = _fetch_instagram_hd_profile_info(clean_user, owner_id, lsd, csrf)
    hd_pic = ((gql_user.get("hd_profile_pic_url_info") or {}).get("url") or "").strip()
    if hd_pic:
        profile_pic_url = hd_pic
    if gql_user.get("full_name"):
        full_name = gql_user["full_name"]
    if gql_user.get("username"):
        uname = gql_user["username"]
    if followers is None and gql_user.get("follower_count") is not None:
        followers = gql_user.get("follower_count")
    if posts_count is None and gql_user.get("media_count") is not None:
        posts_count = gql_user.get("media_count")

    if not profile_pic_url:
        raise ValueError(f"@{clean_user} profili bulunamadı veya gizli.")

    meta_parts = [f"@{uname}"]
    if followers is not None:
        meta_parts.append(f"{_format_compact_number(followers)} Takipçi")
    if posts_count is not None:
        meta_parts.append(f"{posts_count} Gönderi")
    uploader_label = " • ".join(meta_parts)

    entries: list[dict[str, Any]] = [
        {
            "index": 1,
            "id": f"{uname}_pp",
            "title": f"Profil Fotoğrafı (@{uname})",
            "url": f"{profile_pic_url}#ig_photo",
            "is_image": True,
            "duration": None,
            "duration_text": "Profil Fotoğrafı (JPG)",
            "thumbnail": profile_pic_url,
            "uploader": f"@{uname}",
        }
    ]

    media_list = ctx.get("graphql_media") or []
    for item in media_list:
        sm = item.get("shortcode_media") or item
        if not isinstance(sm, dict):
            continue
        typename = sm.get("__typename") or ""
        shortcode = sm.get("shortcode") or ""
        caption_edges = (sm.get("edge_media_to_caption") or {}).get("edges") or []
        caption_text = ""
        if caption_edges and isinstance(caption_edges[0], dict):
            caption_text = (
                (caption_edges[0].get("node") or {}).get("text") or ""
            ).strip()
        short_caption = re.sub(r"\s+", " ", caption_text)[:60] if caption_text else shortcode

        resources = sm.get("display_resources") or []
        best_display = (
            (resources[-1].get("src") if resources else "")
            or sm.get("display_url")
            or profile_pic_url
        )

        if typename == "GraphSidecar" and "edge_sidecar_to_children" in sm:
            child_edges = (sm.get("edge_sidecar_to_children") or {}).get("edges") or []
            for c_idx, edge in enumerate(child_edges, start=1):
                node = (edge or {}).get("node") or {}
                c_res = node.get("display_resources") or []
                c_img = (
                    (c_res[-1].get("src") if c_res else "")
                    or node.get("display_url")
                    or best_display
                )
                c_is_video = bool(node.get("is_video"))
                idx_num = len(entries) + 1
                if c_is_video and shortcode:
                    entries.append(
                        {
                            "index": idx_num,
                            "id": f"{shortcode}_{c_idx}",
                            "title": f"Karusel Video {c_idx} — {short_caption}",
                            "url": f"https://www.instagram.com/p/{shortcode}/",
                            "is_image": False,
                            "duration": None,
                            "duration_text": "Karusel Video",
                            "thumbnail": c_img,
                            "uploader": f"@{uname}",
                        }
                    )
                elif c_img:
                    entries.append(
                        {
                            "index": idx_num,
                            "id": f"{shortcode}_{c_idx}",
                            "title": f"Karusel Fotoğraf {c_idx} — {short_caption}",
                            "url": f"{c_img}#ig_photo",
                            "is_image": True,
                            "duration": None,
                            "duration_text": "Karusel Fotoğraf (JPG)",
                            "thumbnail": c_img,
                            "uploader": f"@{uname}",
                        }
                    )
        elif sm.get("is_video") or typename == "GraphVideo":
            if shortcode:
                idx_num = len(entries) + 1
                entries.append(
                    {
                        "index": idx_num,
                        "id": shortcode,
                        "title": f"Reels / Video — {short_caption}",
                        "url": f"https://www.instagram.com/reel/{shortcode}/",
                        "is_image": False,
                        "duration": None,
                        "duration_text": "Reels / Video (MP4)",
                        "thumbnail": best_display,
                        "uploader": f"@{uname}",
                    }
                )
        elif best_display:
            idx_num = len(entries) + 1
            entries.append(
                {
                    "index": idx_num,
                    "id": shortcode or f"post_{idx_num}",
                    "title": f"Gönderi Fotoğrafı — {short_caption}",
                    "url": f"{best_display}#ig_photo",
                    "is_image": True,
                    "duration": None,
                    "duration_text": "Fotoğraf (JPG)",
                    "thumbnail": best_display,
                    "uploader": f"@{uname}",
                }
            )

    if len(entries) == 1:
        return {
            "platform": "instagram",
            "is_profile": True,
            "is_playlist": False,
            "is_image": True,
            "id": uname,
            "title": f"{full_name} (@{uname}) — Profil Fotoğrafı",
            "uploader": uploader_label,
            "duration": None,
            "duration_text": "Profil",
            "thumbnail": profile_pic_url,
            "image_url": profile_pic_url,
            "profile_pic_url": f"{profile_pic_url}#ig_photo",
            "view_count": followers,
            "qualities": ["best"],
        }

    return {
        "platform": "instagram",
        "is_profile": True,
        "is_playlist": True,
        "is_image": False,
        "id": uname,
        "title": f"{full_name} (@{uname})",
        "uploader": uploader_label,
        "thumbnail": profile_pic_url,
        "profile_pic_url": f"{profile_pic_url}#ig_photo",
        "count": len(entries),
        "entries": entries,
        "qualities": ["best", "1080", "720", "480", "360"],
    }


def _extract_info_sync(url: str, platform: str) -> dict[str, Any]:
    url = _normalize_input_url(url)
    if platform == "instagram":
        prof_user = _extract_instagram_profile_username(url)
        if prof_user:
            return _extract_instagram_profile_sync(prof_user)

    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "ignoreerrors": False,
        "ignore_no_formats_error": True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception:
        if platform == "instagram":
            fb = _extract_instagram_embed_fallback(url)
            if fb is not None:
                return fb
        raise

    if not info:
        if platform == "instagram":
            fb = _extract_instagram_embed_fallback(url)
            if fb is not None:
                return fb
        raise ValueError("Video veya oynatma listesi bilgisi alınamadı.")

    p_label = _platform_label(platform)
    is_playlist = info.get("_type") == "playlist" or "entries" in info

    if is_playlist:
        raw_entries = [e for e in (info.get("entries") or []) if e]
        entries = []
        for idx, entry in enumerate(raw_entries, start=1):
            entry_id = entry.get("id") or str(idx)
            entry_url = entry.get("url") or entry.get("webpage_url")
            if platform == "youtube":
                if entry_url and not entry_url.startswith("http"):
                    entry_url = f"https://www.youtube.com/watch?v={entry_url}"
                if not entry_url:
                    entry_url = f"https://www.youtube.com/watch?v={entry_id}"

            thumbnails = entry.get("thumbnails") or []
            thumb = (
                (thumbnails[-1].get("url") if thumbnails else "")
                or entry.get("thumbnail")
                or ""
            )
            if not thumb and platform == "youtube" and entry.get("id"):
                thumb = f"https://i.ytimg.com/vi/{entry['id']}/hqdefault.jpg"

            entry_formats = [
                f
                for f in (entry.get("formats") or [])
                if f.get("url") and f.get("vcodec") not in (None, "none")
            ]
            entry_is_image = (
                platform == "instagram"
                and not entry_formats
                and not entry.get("duration")
                and bool(thumb)
            )
            if entry_is_image:
                entry_url = f"{thumb}#ig_photo"
            elif (
                platform == "instagram"
                and entry_formats
                and not (entry_url and "instagram.com/" in entry_url)
            ):
                entry_url = entry_formats[-1]["url"]

            entries.append(
                {
                    "index": idx,
                    "id": entry_id,
                    "title": entry.get("title") or f"Öğe {idx}",
                    "url": entry_url or url,
                    "is_image": entry_is_image,
                    "duration": entry.get("duration"),
                    "duration_text": (
                        "Fotoğraf"
                        if entry_is_image
                        else _format_duration(entry.get("duration"))
                    ),
                    "thumbnail": thumb,
                    "uploader": entry.get("uploader") or entry.get("channel") or "",
                }
            )

        first_thumb = entries[0]["thumbnail"] if entries else ""
        return {
            "platform": platform,
            "is_playlist": True,
            "is_image": False,
            "title": info.get("title") or f"{p_label} Oynatma Listesi",
            "uploader": info.get("uploader") or info.get("channel") or p_label,
            "thumbnail": info.get("thumbnail") or first_thumb,
            "count": len(entries),
            "entries": entries,
            "qualities": ["best", "1080", "720", "480", "360"],
        }

    thumbnails = info.get("thumbnails") or []
    best_thumb = (
        (thumbnails[-1].get("url") if thumbnails else "")
        or info.get("thumbnail")
        or ""
    )
    formats = info.get("formats") or []
    video_formats = [
        f
        for f in formats
        if f.get("url") and f.get("vcodec") not in (None, "none")
    ]
    if not video_formats and not info.get("url"):
        if platform == "instagram" and not best_thumb:
            fb = _extract_instagram_embed_fallback(url)
            if fb is not None:
                return fb
        if best_thumb:
            return {
                "platform": platform,
                "is_playlist": False,
                "is_image": True,
                "id": info.get("id", ""),
                "title": info.get("title") or f"{p_label} Fotoğrafı",
                "uploader": info.get("uploader")
                or info.get("channel")
                or info.get("creator")
                or p_label,
                "duration": None,
                "duration_text": "Fotoğraf",
                "thumbnail": best_thumb,
                "image_url": best_thumb,
                "view_count": info.get("view_count"),
                "qualities": ["best"],
            }

    available_heights = sorted(
        {
            int(f["height"])
            for f in formats
            if f.get("height") and f.get("vcodec") not in (None, "none")
        },
        reverse=True,
    )
    standard_heights = [2160, 1440, 1080, 720, 480, 360]
    qualities = ["best"] + [
        str(h) for h in standard_heights if any(ah >= h for ah in available_heights)
    ]
    if len(qualities) == 1:
        qualities = ["best", "1080", "720", "480", "360"]

    return {
        "platform": platform,
        "is_playlist": False,
        "is_image": False,
        "id": info.get("id", ""),
        "title": info.get("title") or f"{p_label} Videosu",
        "uploader": info.get("uploader")
        or info.get("channel")
        or info.get("creator")
        or p_label,
        "duration": info.get("duration"),
        "duration_text": _format_duration(info.get("duration")),
        "thumbnail": best_thumb,
        "view_count": info.get("view_count"),
        "qualities": qualities,
    }


def _update_job(job_id: str, **updates: Any) -> None:
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(updates)


def _build_mp4_format(quality: str) -> str:
    if quality == "best":
        return (
            "bestvideo[vcodec~='^(avc|h264)'][ext=mp4]+bestaudio[ext=m4a]/"
            "best[vcodec~='^(avc|h264)'][ext=mp4]/"
            "bestvideo[ext=mp4]+bestaudio[ext=m4a]/"
            "bestvideo+bestaudio/best[ext=mp4]/best"
        )
    return (
        f"bestvideo[height<={quality}][vcodec~='^(avc|h264)'][ext=mp4]+bestaudio[ext=m4a]/"
        f"best[height<={quality}][vcodec~='^(avc|h264)'][ext=mp4]/"
        f"bestvideo[height<={quality}][ext=mp4]+bestaudio[ext=m4a]/"
        f"bestvideo[height<={quality}]+bestaudio/"
        f"best[height<={quality}][ext=mp4]/"
        f"best[height<={quality}]/best"
    )


def _build_ydl_opts(
    output_dir: Path,
    format_type: str,
    quality: str,
    progress_hook: Any,
    postprocessor_hook: Any,
) -> dict[str, Any]:
    outtmpl = str(output_dir / "%(title).120s.%(ext)s")
    opts: dict[str, Any] = {
        "outtmpl": outtmpl,
        "ffmpeg_location": FFMPEG_EXE,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "restrictfilenames": False,
        "progress_hooks": [progress_hook],
        "postprocessor_hooks": [postprocessor_hook],
        "concurrent_fragment_downloads": 16,
        "http_chunk_size": 10485760,
        "retries": 10,
        "fragment_retries": 10,
        "cachedir": False,
    }

    if format_type == "mp3":
        bitrate = quality if quality in {"320", "192", "128"} else "192"
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": bitrate,
            }
        ]
    else:
        opts["format"] = _build_mp4_format(quality)
        opts["merge_output_format"] = "mp4"
        opts["postprocessors"] = [{"key": "FFmpegCopyStream"}]
        opts["postprocessor_args"] = {
            "CopyStream": [
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "128k",
                "-ar", "44100",
                "-af", "aresample=async=1",
                "-avoid_negative_ts", "make_zero",
                "-movflags", "+faststart",
            ]
        }

    return opts


def _resolve_photo_sync(url: str) -> tuple[str, str, dict[str, str]]:
    default_headers = {
        "User-Agent": _IG_BROWSER_UA,
        "Referer": "https://www.instagram.com/",
    }
    clean = url.strip()
    if clean.endswith("#ig_photo") or re.match(
        r"^https?://[^\s/]*\.(cdninstagram\.com|fbcdn\.net)/.+",
        clean,
        re.IGNORECASE,
    ):
        return "instagram_fotograf", clean.split("#")[0], default_headers

    info = _extract_info_sync(clean, _detect_platform(clean) or "instagram")
    img_url = info.get("image_url") or info.get("thumbnail") or ""
    if not img_url:
        raise ValueError("Fotoğraf bağlantısı bulunamadı.")
    title = _sanitize_filename(info.get("title") or "instagram_fotograf")
    return title, img_url, default_headers


def _run_download_job(job_id: str, req: DownloadRequest) -> None:
    job_dir = DOWNLOAD_ROOT / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    _update_job(job_id, job_dir=str(job_dir), status="downloading")

    targets = req.selected_urls if req.selected_urls else [req.url]
    total_items = len(targets)
    downloaded_files: list[Path] = []

    try:
        for idx, target_url in enumerate(targets, start=1):
            _update_job(
                job_id,
                current_item=idx,
                total_items=total_items,
                status="downloading",
            )

            def progress_hook(d: dict[str, Any]) -> None:
                status = d.get("status")
                if status == "downloading":
                    total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                    downloaded = d.get("downloaded_bytes") or 0
                    item_pct = (downloaded / total * 100.0) if total > 0 else 0.0
                    overall_pct = ((idx - 1) + (item_pct / 100.0)) / total_items * 100.0
                    _update_job(
                        job_id,
                        status="downloading",
                        progress=round(min(overall_pct, 99.0), 1),
                        speed=d.get("speed") or 0,
                        eta=d.get("eta"),
                        downloaded_bytes=downloaded,
                        total_bytes=total,
                    )
                elif status == "finished":
                    overall_pct = (idx / total_items) * 95.0
                    _update_job(
                        job_id,
                        status="processing",
                        progress=round(overall_pct, 1),
                    )

            def postprocessor_hook(d: dict[str, Any]) -> None:
                if d.get("status") == "started":
                    _update_job(job_id, status="processing")

            item_dir = job_dir / f"item_{idx}"
            item_dir.mkdir(parents=True, exist_ok=True)

            if target_url.endswith("#ig_photo") or req.format_type == "jpg":
                title_part, img_url, hdrs = _resolve_photo_sync(target_url)
                photo_path = item_dir / f"{title_part}_{idx}.jpg"
                photo_req = urllib.request.Request(img_url, headers=hdrs)
                with urllib.request.urlopen(photo_req, timeout=30) as resp:
                    photo_path.write_bytes(resp.read())
                downloaded_files.append(photo_path)
                _update_job(
                    job_id,
                    current_title=title_part,
                    progress=round(idx / total_items * 95.0, 1),
                )
                continue

            ydl_opts = _build_ydl_opts(
                output_dir=item_dir,
                format_type=req.format_type,
                quality=req.quality,
                progress_hook=progress_hook,
                postprocessor_hook=postprocessor_hook,
            )

            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(target_url, download=True)
                    if info:
                        _update_job(job_id, current_title=info.get("title") or "")
            except Exception:
                if _detect_platform(target_url) == "instagram":
                    title_part, img_url, hdrs = _resolve_photo_sync(target_url)
                    photo_path = item_dir / f"{title_part}_{idx}.jpg"
                    photo_req = urllib.request.Request(img_url, headers=hdrs)
                    with urllib.request.urlopen(photo_req, timeout=30) as resp:
                        photo_path.write_bytes(resp.read())
                else:
                    raise

            files_in_item = [p for p in item_dir.iterdir() if p.is_file()]
            downloaded_files.extend(files_in_item)

        if not downloaded_files:
            raise RuntimeError("İndirilen dosya bulunamadı.")

        if len(downloaded_files) == 1:
            final_file = downloaded_files[0]
            _update_job(
                job_id,
                status="completed",
                progress=100.0,
                file_path=str(final_file),
                filename=final_file.name,
                speed=0,
                eta=0,
            )
        else:
            _update_job(job_id, status="zipping", progress=97.0)
            archive_base = _sanitize_filename(req.title or "youtube_playlist")
            zip_path = job_dir / f"{archive_base}.zip"
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as zf:
                used_names: set[str] = set()
                for fpath in downloaded_files:
                    arcname = fpath.name
                    if arcname in used_names:
                        arcname = f"{fpath.stem}_{len(used_names)}{fpath.suffix}"
                    used_names.add(arcname)
                    zf.write(fpath, arcname=arcname)

            _update_job(
                job_id,
                status="completed",
                progress=100.0,
                file_path=str(zip_path),
                filename=zip_path.name,
                speed=0,
                eta=0,
            )
    except Exception as exc:
        _update_job(
            job_id,
            status="error",
            error=str(exc) or "İndirme sırasında bir hata oluştu.",
        )


@app.get("/", response_class=HTMLResponse)
async def serve_home() -> HTMLResponse:
    index_path = STATIC_DIR / "index.html"
    return HTMLResponse(index_path.read_text(encoding="utf-8"))


@app.post("/api/info")
async def get_video_info(payload: InfoRequest) -> dict[str, Any]:
    url = _normalize_input_url(payload.url)
    platform = _detect_platform(url)
    if not platform:
        raise HTTPException(
            status_code=400,
            detail="Lütfen geçerli bir YouTube, TikTok, Instagram veya X (Twitter) bağlantısı girin.",
        )

    _cleanup_old_jobs()
    loop = asyncio.get_running_loop()
    try:
        return await loop.run_in_executor(executor, _extract_info_sync, url, platform)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Bilgi alınamadı: {exc}",
        ) from exc


@app.post("/api/download")
async def start_download(payload: DownloadRequest) -> dict[str, str]:
    url = _normalize_input_url(payload.url)
    payload.url = url
    if not _detect_platform(url):
        raise HTTPException(
            status_code=400,
            detail="Geçersiz YouTube, TikTok, Instagram veya X (Twitter) bağlantısı.",
        )

    if payload.selected_urls:
        normalized_sel = [_normalize_input_url(u) for u in payload.selected_urls]
        for sel_url in normalized_sel:
            if not _detect_platform(sel_url):
                raise HTTPException(
                    status_code=400,
                    detail="Seçilen bağlantılardan biri geçersiz.",
                )
        payload.selected_urls = normalized_sel

    _cleanup_old_jobs()
    job_id = uuid.uuid4().hex
    with jobs_lock:
        jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "progress": 0.0,
            "speed": 0,
            "eta": None,
            "downloaded_bytes": 0,
            "total_bytes": 0,
            "current_item": 0,
            "total_items": len(payload.selected_urls) if payload.selected_urls else 1,
            "current_title": payload.title or "",
            "filename": None,
            "file_path": None,
            "error": None,
            "created_at": time.time(),
        }

    executor.submit(_run_download_job, job_id, payload)
    return {"job_id": job_id}


@app.get("/api/status/{job_id}")
async def get_job_status(job_id: str) -> dict[str, Any]:
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="İndirme görevi bulunamadı.")
        return {
            "job_id": job["job_id"],
            "status": job["status"],
            "progress": job["progress"],
            "speed": job["speed"],
            "eta": job["eta"],
            "downloaded_bytes": job["downloaded_bytes"],
            "total_bytes": job["total_bytes"],
            "current_item": job["current_item"],
            "total_items": job["total_items"],
            "current_title": job["current_title"],
            "filename": job["filename"],
            "error": job["error"],
        }


@app.get("/api/file/{job_id}")
async def download_file(job_id: str) -> FileResponse:
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Dosya bulunamadı.")
        if job["status"] != "completed" or not job.get("file_path"):
            raise HTTPException(status_code=400, detail="Dosya henüz hazır değil.")
        file_path = Path(job["file_path"])
        filename = job.get("filename") or file_path.name

    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Dosya diskte bulunamadı.")

    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="application/octet-stream",
    )


class _NoVideoStreamError(ValueError):
    pass


def _resolve_stream_sync(
    url: str, format_type: str, quality: str
) -> tuple[str, list[str], list[dict[str, str]], bool]:
    if format_type == "mp3":
        fmt_selector = "bestaudio/best"
    else:
        fmt_selector = _build_mp4_format(quality)

    ydl_opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "cachedir": False,
        "ignore_no_formats_error": True,
        "format": fmt_selector,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        cookie_header = "; ".join(f"{c.name}={c.value}" for c in ydl.cookiejar)

    if not info:
        raise ValueError("Video akışı alınamadı.")

    def _merge_headers(base: dict[str, str] | None) -> dict[str, str]:
        merged = dict(base or {})
        if cookie_header and "Cookie" not in merged:
            merged["Cookie"] = cookie_header
        return merged

    title = _sanitize_filename(info.get("title") or "video")
    req_formats = info.get("requested_formats")
    # Sadece kesin AAC-LC (mp4a.40.2) ise sesi kopyalıyoruz. TikTok sesi "aac" olarak
    # raporlanıyor ama aslında HE-AACv2; Android oynatıcılarda ses/görüntü kaymasına
    # yol açtığı için bu ve bilinmeyen tüm durumlarda AAC-LC'ye yeniden kodluyoruz.
    audio_is_aac = False
    headers_list: list[dict[str, str]] = []
    if req_formats:
        urls = [f["url"] for f in req_formats if f.get("url")]
        headers_list = [
            _merge_headers(f.get("http_headers") or info.get("http_headers"))
            for f in req_formats
            if f.get("url")
        ]
        if len(req_formats) >= 2:
            acodec = (req_formats[1].get("acodec") or "").lower()
            audio_is_aac = acodec == "mp4a.40.2"
    elif info.get("url"):
        urls = [info["url"]]
        headers_list = [_merge_headers(info.get("http_headers"))]
        acodec = (info.get("acodec") or "").lower()
        audio_is_aac = acodec == "mp4a.40.2"
    else:
        if info.get("thumbnails") or info.get("thumbnail"):
            raise _NoVideoStreamError("Bu gönderi video içermiyor, fotoğraf olabilir.")
        raise ValueError("İndirilebilir akış URL'si bulunamadı.")

    return title, urls, headers_list, audio_is_aac


def _ffmpeg_header_args(hdrs: dict[str, str]) -> list[str]:
    if not hdrs:
        return []
    lines = "".join(f"{k}: {v}\r\n" for k, v in hdrs.items() if v)
    return ["-headers", lines] if lines else []


def _stream_ffmpeg(cmd: list[str]) -> Iterator[bytes]:
    chunk_size = 524288
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=chunk_size,
    )
    try:
        assert proc.stdout is not None
        while True:
            chunk = proc.stdout.read(chunk_size)
            if not chunk:
                break
            yield chunk
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


@app.post("/api/prepare-direct")
async def prepare_direct_download(payload: DownloadRequest) -> dict[str, str]:
    clean_url = _normalize_input_url(payload.url)
    if not _detect_platform(clean_url):
        raise HTTPException(
            status_code=400,
            detail="Geçersiz YouTube, TikTok, Instagram veya X (Twitter) bağlantısı.",
        )

    loop = asyncio.get_running_loop()
    is_image = (
        payload.format_type == "jpg"
        or clean_url.endswith("#ig_photo")
        or bool(_extract_instagram_profile_username(clean_url))
    )
    audio_is_aac = False
    try:
        if is_image:
            title, img_url, hdrs = await loop.run_in_executor(
                executor, _resolve_photo_sync, clean_url
            )
            stream_urls = [img_url]
            stream_headers = [hdrs]
        else:
            try:
                title, stream_urls, stream_headers, audio_is_aac = await loop.run_in_executor(
                    executor,
                    _resolve_stream_sync,
                    clean_url,
                    payload.format_type,
                    payload.quality,
                )
            except _NoVideoStreamError:
                title, img_url, hdrs = await loop.run_in_executor(
                    executor, _resolve_photo_sync, clean_url
                )
                stream_urls = [img_url]
                stream_headers = [hdrs]
                is_image = True
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Akış alınamadı: {exc}") from exc

    token = uuid.uuid4().hex
    with jobs_lock:
        now = time.time()
        expired = [
            k for k, v in direct_tokens.items() if now - v["created_at"] > 300
        ]
        for k in expired:
            direct_tokens.pop(k, None)
        direct_tokens[token] = {
            "title": title,
            "stream_urls": stream_urls,
            "stream_headers": stream_headers,
            "audio_is_aac": audio_is_aac,
            "is_image": is_image,
            "format_type": "jpg" if is_image else payload.format_type,
            "quality": payload.quality,
            "created_at": now,
        }

    return {"stream_url": f"/api/stream/{token}"}


@app.get("/api/stream/{token}")
async def stream_direct_download(token: str) -> StreamingResponse:
    with jobs_lock:
        item = direct_tokens.pop(token, None)
    if not item:
        raise HTTPException(status_code=404, detail="İndirme bağlantısının süresi doldu.")

    title: str = item["title"]
    stream_urls: list[str] = item["stream_urls"]
    stream_headers: list[dict[str, str]] = item.get("stream_headers") or []
    audio_is_aac: bool = item.get("audio_is_aac", False)
    is_image: bool = item.get("is_image", False)
    format_type: str = item["format_type"]
    quality: str = item["quality"]

    if is_image or format_type == "jpg":
        filename = f"{title}.jpg"
        ascii_fallback = re.sub(r"[^\x20-\x7E]", "_", filename)
        quoted_utf8 = urllib.parse.quote(filename)
        headers = {
            "Content-Disposition": (
                f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quoted_utf8}'
            )
        }
        req_headers = stream_headers[0] if stream_headers else {"User-Agent": _IG_BROWSER_UA}

        def _iter_photo() -> Iterator[bytes]:
            req = urllib.request.Request(stream_urls[0], headers=req_headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    yield chunk

        return StreamingResponse(
            _iter_photo(),
            media_type="image/jpeg",
            headers=headers,
        )

    reconnect_args = [
        "-reconnect",
        "1",
        "-reconnect_streamed",
        "1",
        "-reconnect_delay_max",
        "5",
    ]

    if format_type == "mp3":
        bitrate = quality if quality in {"320", "192", "128"} else "192"
        first_headers = _ffmpeg_header_args(
            stream_headers[0] if stream_headers else {}
        )
        cmd = [
            FFMPEG_EXE,
            "-loglevel",
            "error",
            "-threads",
            "0",
            *reconnect_args,
            *first_headers,
            "-i",
            stream_urls[0],
            "-vn",
            "-b:a",
            f"{bitrate}k",
            "-f",
            "mp3",
            "pipe:1",
        ]
        ext = "mp3"
        media_type = "audio/mpeg"
    else:
        cmd = [FFMPEG_EXE, "-loglevel", "error", "-threads", "0"]
        for i, s_url in enumerate(stream_urls[:2]):
            hdrs = _ffmpeg_header_args(
                stream_headers[i] if i < len(stream_headers) else {}
            )
            cmd.extend([*reconnect_args, *hdrs, "-i", s_url])
        if audio_is_aac:
            cmd.extend(["-c", "copy"])
        else:
            cmd.extend(
                [
                    "-c:v", "copy",
                    "-c:a", "aac",
                    "-b:a", "128k",
                    "-ar", "44100",
                    "-af", "aresample=async=1",
                ]
            )
        cmd.extend(
            [
                "-avoid_negative_ts", "make_zero",
                "-f", "mp4",
                "-movflags", "frag_keyframe+empty_moov",
                "pipe:1",
            ]
        )
        ext = "mp4"
        media_type = "video/mp4"

    filename = f"{title}.{ext}"
    ascii_fallback = re.sub(r"[^\x20-\x7E]", "_", filename)
    quoted_utf8 = urllib.parse.quote(filename)
    headers = {
        "Content-Disposition": (
            f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quoted_utf8}'
        )
    }

    gen = _stream_ffmpeg(cmd)
    first_chunk = next(gen, b"")
    if not first_chunk:
        raise HTTPException(status_code=502, detail="Video akışı başlatılamadı.")

    def _iter_stream() -> Iterator[bytes]:
        yield first_chunk
        yield from gen

    return StreamingResponse(
        _iter_stream(),
        media_type=media_type,
        headers=headers,
    )


_ALLOWED_IMAGE_HOSTS = (
    "cdninstagram.com",
    "fbcdn.net",
    "tiktokcdn.com",
    "ytimg.com",
    "twimg.com",
)


@app.get("/api/proxy-image")
async def proxy_image(url: str = Query(..., min_length=10, max_length=2048)) -> StreamingResponse:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not any(
        host == allowed or host.endswith(f".{allowed}")
        for allowed in _ALLOWED_IMAGE_HOSTS
    ):
        raise HTTPException(status_code=400, detail="Desteklenmeyen görsel adresi.")

    def _iter_img() -> Iterator[bytes]:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": _IG_BROWSER_UA,
                "Referer": "https://www.instagram.com/",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                yield chunk

    return StreamingResponse(_iter_img(), media_type="image/jpeg")
