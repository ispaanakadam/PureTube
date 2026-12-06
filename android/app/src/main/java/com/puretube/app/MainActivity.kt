package com.puretube.app

import android.Manifest
import android.annotation.SuppressLint
import android.content.ClipboardManager
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.media.MediaScannerConnection
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.MediaStore
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.text.HtmlCompat
import androidx.lifecycle.lifecycleScope
import com.puretube.app.databinding.ActivityMainBinding
import com.yausername.youtubedl_android.YoutubeDL
import com.yausername.youtubedl_android.YoutubeDLRequest
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import org.json.JSONTokener
import java.io.ByteArrayInputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private var pendingDownloadPayload: String? = null
    private var pendingSharedUrl: String? = null
    private var pageLoaded: Boolean = false

    private val igBrowserUa = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    private val igReservedPaths = setOf(
        "p", "reel", "reels", "tv", "stories", "explore", "accounts",
        "direct", "about", "legal", "developer", "graphql", "api", "share"
    )

    private val storagePermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        val payload = pendingDownloadPayload
        pendingDownloadPayload = null
        if (granted && payload != null) {
            executeNativeDownload(payload)
        } else if (!granted) {
            sendDownloadError("İndirme için depolama izni gerekiyor.")
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        setupWebView()
        handleIncomingIntent(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIncomingIntent(intent)
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun setupWebView() {
        binding.webView.setBackgroundColor(Color.parseColor("#080A0F"))
        binding.webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            databaseEnabled = true
            mediaPlaybackRequiresUserGesture = false
            mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
            cacheMode = WebSettings.LOAD_NO_CACHE
        }

        binding.webView.addJavascriptInterface(NativeBridge(), "NativeAndroid")

        binding.webView.webViewClient = object : WebViewClient() {
            override fun shouldInterceptRequest(
                view: WebView?,
                request: WebResourceRequest?
            ): WebResourceResponse? {
                val uri = request?.url ?: return null
                val host = uri.host?.lowercase().orEmpty()
                val path = uri.path.orEmpty()

                if (host == "puretube.local") {
                    if (path == "/api/proxy-image") {
                        val targetUrl = uri.getQueryParameter("url") ?: return null
                        return proxyRemoteImage(targetUrl)
                    }
                    val assetRel = when {
                        path == "/" || path == "/index.html" -> "web/index.html"
                        path.startsWith("/static/") -> "web/" + path.removePrefix("/static/")
                        else -> "web/" + path.removePrefix("/")
                    }
                    val mime = when {
                        assetRel.endsWith(".html") -> "text/html"
                        assetRel.endsWith(".css") -> "text/css"
                        assetRel.endsWith(".js") -> "application/javascript"
                        assetRel.endsWith(".svg") -> "image/svg+xml"
                        assetRel.endsWith(".json") -> "application/json"
                        else -> "application/octet-stream"
                    }
                    return try {
                        val stream = assets.open(assetRel)
                        WebResourceResponse(mime, "UTF-8", stream)
                    } catch (_: Exception) {
                        WebResourceResponse(
                            "text/plain",
                            "UTF-8",
                            404,
                            "Not Found",
                            emptyMap(),
                            ByteArrayInputStream(ByteArray(0))
                        )
                    }
                }
                return super.shouldInterceptRequest(view, request)
            }

            override fun onPageFinished(view: WebView?, url: String?) {
                super.onPageFinished(view, url)
                pageLoaded = true
                pendingSharedUrl?.let { shared ->
                    pendingSharedUrl = null
                    evalJs("window.onNativeSharedUrl(${JSONObject.quote(shared)})")
                }
            }
        }

        binding.webView.loadUrl("https://puretube.local/")
    }

    private fun proxyRemoteImage(targetUrl: String): WebResourceResponse {
        return try {
            val conn = (URL(targetUrl).openConnection() as HttpURLConnection).apply {
                connectTimeout = 12000
                readTimeout = 15000
                setRequestProperty("User-Agent", igBrowserUa)
                setRequestProperty("Referer", "https://www.instagram.com/")
            }
            val bytes = conn.inputStream.use { it.readBytes() }
            conn.disconnect()
            WebResourceResponse("image/jpeg", "binary", ByteArrayInputStream(bytes))
        } catch (_: Exception) {
            WebResourceResponse("image/jpeg", "binary", ByteArrayInputStream(ByteArray(0)))
        }
    }

    private fun evalJs(script: String) {
        runOnUiThread {
            if (!isFinishing && !isDestroyed) {
                binding.webView.evaluateJavascript(script, null)
            }
        }
    }

    private fun handleIncomingIntent(intent: Intent?) {
        if (intent?.action == Intent.ACTION_SEND && intent.type == "text/plain") {
            val sharedText = intent.getStringExtra(Intent.EXTRA_TEXT) ?: return
            val extractedUrl = Regex("""https?://\S+""").find(sharedText)?.value ?: return
            if (pageLoaded) {
                evalJs("window.onNativeSharedUrl(${JSONObject.quote(extractedUrl)})")
            } else {
                pendingSharedUrl = extractedUrl
            }
        }
    }

    inner class NativeBridge {
        @JavascriptInterface
        fun getClipboardText(): String {
            return try {
                val clipboard = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                clipboard.primaryClip?.getItemAt(0)?.text?.toString()?.trim().orEmpty()
            } catch (_: Exception) {
                ""
            }
        }

        @JavascriptInterface
        fun analyzeUrl(rawUrl: String) {
            performAnalyze(rawUrl)
        }

        @JavascriptInterface
        fun startDownload(payloadJson: String) {
            runOnUiThread {
                if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q &&
                    ContextCompat.checkSelfPermission(
                        this@MainActivity,
                        Manifest.permission.WRITE_EXTERNAL_STORAGE
                    ) != PackageManager.PERMISSION_GRANTED
                ) {
                    pendingDownloadPayload = payloadJson
                    storagePermissionLauncher.launch(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                } else {
                    executeNativeDownload(payloadJson)
                }
            }
        }

        @JavascriptInterface
        fun updateEngine() {
            lifecycleScope.launch(Dispatchers.IO) {
                val msg = try {
                    val status = YoutubeDL.getInstance().updateYoutubeDL(
                        this@MainActivity,
                        YoutubeDL.UpdateChannel._STABLE
                    )
                    when (status) {
                        YoutubeDL.UpdateStatus.DONE -> "İndirme motoru (yt-dlp) başarıyla güncellendi!"
                        YoutubeDL.UpdateStatus.ALREADY_UP_TO_DATE -> "İndirme motoru zaten en güncel sürümde."
                        else -> "Güncelleme tamamlandı."
                    }
                } catch (e: Exception) {
                    "Güncelleme hatası: ${e.localizedMessage ?: "Bilinmeyen hata"}"
                }
                evalJs("window.onNativeEngineUpdated(${JSONObject.quote(msg)})")
            }
        }

        @JavascriptInterface
        fun setScreenOrientation(mode: String) {
            runOnUiThread {
                requestedOrientation = when (mode) {
                    "vertical" -> android.content.pm.ActivityInfo.SCREEN_ORIENTATION_USER_PORTRAIT
                    "horizontal" -> android.content.pm.ActivityInfo.SCREEN_ORIENTATION_FULL_SENSOR
                    else -> android.content.pm.ActivityInfo.SCREEN_ORIENTATION_FULL_SENSOR
                }
            }
        }
    }

    private fun normalizeInputUrl(raw: String): String {
        val clean = raw.trim()
        if (Regex("""^@?[A-Za-z0-9._]{1,30}$""").matches(clean)) {
            val uname = clean.removePrefix("@")
            return "https://www.instagram.com/$uname/"
        }
        if (Regex(
                """^(?:www\.|m\.|music\.|vm\.|vt\.|mobile\.)?(?:youtube\.com|youtu\.be|tiktok\.com|instagram\.com|instagr\.am|x\.com|twitter\.com)/.+""",
                RegexOption.IGNORE_CASE
            ).matches(clean)
        ) {
            return "https://$clean"
        }
        return clean
    }

    private fun detectPlatformKey(raw: String): String? {
        val clean = normalizeInputUrl(raw)
        return when {
            Regex("""^https?://(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/.+""", RegexOption.IGNORE_CASE).matches(clean) -> "youtube"
            Regex("""^https?://(www\.|m\.|vm\.|vt\.)?tiktok\.com/.+""", RegexOption.IGNORE_CASE).matches(clean) -> "tiktok"
            Regex("""^https?://(www\.|m\.)?(instagram\.com|instagr\.am)/.+""", RegexOption.IGNORE_CASE).matches(clean) -> "instagram"
            Regex("""^https?://[^\s/]*\.(cdninstagram\.com|fbcdn\.net)/.+""", RegexOption.IGNORE_CASE).matches(clean) -> "instagram"
            Regex("""^https?://(www\.|mobile\.)?(x\.com|twitter\.com)/.+""", RegexOption.IGNORE_CASE).matches(clean) -> "x"
            else -> null
        }
    }

    private fun extractInstagramProfileUsername(url: String): String? {
        val clean = normalizeInputUrl(url)
        val m = Regex(
            """^https?://(?:www\.|m\.)?(?:instagram\.com|instagr\.am)/([A-Za-z0-9._]{1,30})/?(?:\?.*)?$""",
            RegexOption.IGNORE_CASE
        ).find(clean) ?: return null
        val uname = m.groupValues[1]
        return if (uname.lowercase() in igReservedPaths) null else uname
    }

    private fun formatDuration(seconds: Int): String {
        if (seconds <= 0) return "0:00"
        val h = seconds / 3600
        val m = (seconds % 3600) / 60
        val s = seconds % 60
        return if (h > 0) String.format("%d:%02d:%02d", h, m, s) else String.format("%d:%02d", m, s)
    }

    private fun formatCompactNumber(n: Long): String {
        if (n >= 1_000_000) return String.format("%.1fM", n / 1_000_000.0)
        if (n >= 1_000) return String.format("%.1fB", n / 1_000.0)
        return n.toString()
    }

    private fun fetchInstagramHdProfilePic(
        username: String,
        ownerId: String,
        lsd: String,
        csrf: String
    ): String? {
        if (ownerId.isBlank()) return null
        val variables = JSONObject().apply {
            put("enable_integrity_filters", true)
            put("id", ownerId)
            put("render_surface", "PROFILE")
            put("__relay_internal__pv__PolarisCannesGuardianExperienceEnabledrelayprovider", false)
            put("__relay_internal__pv__PolarisCASB976ProfileEnabledrelayprovider", false)
            put("__relay_internal__pv__PolarisProfileInformTreatmentBannerEnabledrelayprovider", false)
            put("__relay_internal__pv__PolarisWebSchoolsEnabledrelayprovider", false)
            put("__relay_internal__pv__PolarisProfileRingsGradientEnabledrelayprovider", false)
            put("__relay_internal__pv__PolarisRepostsConsumptionEnabledrelayprovider", false)
            put("__relay_internal__pv__PolarisShortDramaEnabledrelayprovider", false)
        }
        val postBody = listOf(
            "av" to "0",
            "__d" to "www",
            "__user" to "0",
            "__a" to "1",
            "__req" to "1",
            "__comet_req" to "7",
            "lsd" to lsd.ifBlank { "AVqbxe3J_YA" },
            "fb_api_caller_class" to "RelayModern",
            "fb_api_req_friendly_name" to "PolarisProfilePageContentQuery",
            "variables" to variables.toString(),
            "server_timestamps" to "true",
            "doc_id" to "40158838120366999"
        ).joinToString("&") { (k, v) ->
            "${URLEncoder.encode(k, "UTF-8")}=${URLEncoder.encode(v, "UTF-8")}"
        }
        val conn = (URL("https://www.instagram.com/graphql/query").openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            doOutput = true
            connectTimeout = 10000
            readTimeout = 10000
            setRequestProperty("User-Agent", igBrowserUa)
            setRequestProperty("Content-Type", "application/x-www-form-urlencoded")
            setRequestProperty("X-IG-App-ID", "936619743392459")
            setRequestProperty("X-FB-LSD", lsd.ifBlank { "AVqbxe3J_YA" })
            setRequestProperty("X-CSRFToken", csrf)
            setRequestProperty("X-FB-Friendly-Name", "PolarisProfilePageContentQuery")
            setRequestProperty("X-ASBD-ID", "359341")
            setRequestProperty("X-IG-WWW-Claim", "0")
            setRequestProperty("Referer", "https://www.instagram.com/$username/")
            setRequestProperty("Origin", "https://www.instagram.com")
        }
        return try {
            conn.outputStream.use { it.write(postBody.toByteArray(Charsets.UTF_8)) }
            if (conn.responseCode !in 200..299) return null
            val raw = conn.inputStream.bufferedReader().use { it.readText() }
            val userObj = JSONObject(raw).optJSONObject("data")?.optJSONObject("user") ?: return null
            userObj.optJSONObject("hd_profile_pic_url_info")?.optString("url", "")?.takeIf { it.isNotBlank() }
        } catch (_: Exception) {
            null
        } finally {
            conn.disconnect()
        }
    }

    private fun extractInstagramProfileJson(username: String): JSONObject? {
        val cleanUser = username.trim().removePrefix("@")
        val conn = (URL("https://www.instagram.com/$cleanUser/embed/").openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 12000
            readTimeout = 12000
            setRequestProperty("User-Agent", igBrowserUa)
            setRequestProperty("Accept-Language", "en-US,en;q=0.9")
        }
        val body = try {
            if (conn.responseCode in 200..299) {
                conn.inputStream.bufferedReader().use { it.readText() }
            } else ""
        } catch (_: Exception) {
            ""
        } finally {
            conn.disconnect()
        }

        val lsd = Regex(""""LSD",\s*\[\],\s*\{"token"\s*:\s*"([^"]+)"""").find(body)?.groupValues?.get(1) ?: "AVqbxe3J_YA"
        val csrf = Regex(""""csrf_token"\s*:\s*"([^"]+)"""").find(body)?.groupValues?.get(1) ?: ""

        val ctxMatch = Regex(""""contextJSON"\s*:\s*("(?:\\.|[^"\\])*")""").find(body) ?: return null
        val decodedJsonStr = JSONTokener(ctxMatch.groupValues[1]).nextValue() as String
        val ctx = JSONObject(decodedJsonStr).optJSONObject("context") ?: return null

        val ownerId = ctx.opt("owner_id")?.toString().orEmpty()
        val fallbackPic = ctx.optString("profile_pic_url", "")
        val profilePicUrl = fetchInstagramHdProfilePic(cleanUser, ownerId, lsd, csrf) ?: fallbackPic
        if (profilePicUrl.isBlank()) return null

        val fullName = ctx.optString("full_name", cleanUser).ifBlank { cleanUser }
        val uname = ctx.optString("username", cleanUser).ifBlank { cleanUser }
        val metaParts = mutableListOf("@$uname")
        if (ctx.has("followers_count") && !ctx.isNull("followers_count")) {
            metaParts.add("${formatCompactNumber(ctx.optLong("followers_count"))} Takipçi")
        }
        if (ctx.has("posts_count") && !ctx.isNull("posts_count")) {
            metaParts.add("${ctx.optLong("posts_count")} Gönderi")
        }
        val uploaderLabel = metaParts.joinToString(" • ")

        val entries = JSONArray()
        entries.put(
            JSONObject().apply {
                put("index", 1)
                put("id", "${uname}_pp")
                put("title", "Profil Fotoğrafı — HD 1080p (@$uname)")
                put("url", "$profilePicUrl#ig_photo")
                put("is_image", true)
                put("duration_text", "Profil Fotoğrafı (JPG)")
                put("thumbnail", profilePicUrl)
                put("uploader", "@$uname")
            }
        )

        val mediaArr = ctx.optJSONArray("graphql_media")
        if (mediaArr != null) {
            for (i in 0 until mediaArr.length()) {
                val entryObj = mediaArr.optJSONObject(i) ?: continue
                val sm = entryObj.optJSONObject("shortcode_media") ?: entryObj
                val typename = sm.optString("__typename", "")
                val shortcode = sm.optString("shortcode", "")
                val resArr = sm.optJSONArray("display_resources")
                val bestImg = if (resArr != null && resArr.length() > 0) {
                    resArr.optJSONObject(resArr.length() - 1)?.optString("src", "").orEmpty()
                } else {
                    sm.optString("display_url", "")
                }

                if (typename == "GraphSidecar" && sm.has("edge_sidecar_to_children")) {
                    val edges = sm.optJSONObject("edge_sidecar_to_children")?.optJSONArray("edges")
                    if (edges != null) {
                        for (c in 0 until edges.length()) {
                            val node = edges.optJSONObject(c)?.optJSONObject("node") ?: continue
                            val cRes = node.optJSONArray("display_resources")
                            val cImg = if (cRes != null && cRes.length() > 0) {
                                cRes.optJSONObject(cRes.length() - 1)?.optString("src", "").orEmpty()
                            } else {
                                node.optString("display_url", bestImg)
                            }
                            val cIsVideo = node.optBoolean("is_video", false)
                            val idxNum = entries.length() + 1
                            if (cIsVideo && shortcode.isNotBlank()) {
                                entries.put(
                                    JSONObject().apply {
                                        put("index", idxNum)
                                        put("id", "${shortcode}_${c + 1}")
                                        put("title", "Karusel Video ${c + 1} ($shortcode)")
                                        put("url", "https://www.instagram.com/p/$shortcode/")
                                        put("is_image", false)
                                        put("duration_text", "Karusel Video")
                                        put("thumbnail", cImg)
                                        put("uploader", "@$uname")
                                    }
                                )
                            } else if (cImg.isNotBlank()) {
                                entries.put(
                                    JSONObject().apply {
                                        put("index", idxNum)
                                        put("id", "${shortcode}_${c + 1}")
                                        put("title", "Karusel Fotoğraf ${c + 1} ($shortcode)")
                                        put("url", "$cImg#ig_photo")
                                        put("is_image", true)
                                        put("duration_text", "Karusel Fotoğraf (JPG)")
                                        put("thumbnail", cImg)
                                        put("uploader", "@$uname")
                                    }
                                )
                            }
                        }
                    }
                } else if (sm.optBoolean("is_video", false) || typename == "GraphVideo") {
                    if (shortcode.isNotBlank()) {
                        val idxNum = entries.length() + 1
                        entries.put(
                            JSONObject().apply {
                                put("index", idxNum)
                                put("id", shortcode)
                                put("title", "Reels / Video ($shortcode)")
                                put("url", "https://www.instagram.com/reel/$shortcode/")
                                put("is_image", false)
                                put("duration_text", "Reels / Video (MP4)")
                                put("thumbnail", bestImg.ifBlank { profilePicUrl })
                                put("uploader", "@$uname")
                            }
                        )
                    }
                } else if (bestImg.isNotBlank()) {
                    val idxNum = entries.length() + 1
                    entries.put(
                        JSONObject().apply {
                            put("index", idxNum)
                            put("id", shortcode.ifBlank { "post_$idxNum" })
                            put("title", "Gönderi Fotoğrafı ($shortcode)")
                            put("url", "$bestImg#ig_photo")
                            put("is_image", true)
                            put("duration_text", "Fotoğraf (JPG)")
                            put("thumbnail", bestImg)
                            put("uploader", "@$uname")
                        }
                    )
                }
            }
        }

        val qualitiesArr = JSONArray().apply {
            listOf("best", "1080", "720", "480", "360").forEach { put(it) }
        }

        return JSONObject().apply {
            put("platform", "instagram")
            put("is_profile", true)
            put("is_playlist", entries.length() > 1)
            put("is_image", entries.length() == 1)
            put("id", uname)
            put("title", "$fullName (@$uname)")
            put("uploader", uploaderLabel)
            put("thumbnail", profilePicUrl)
            put("image_url", profilePicUrl)
            put("profile_pic_url", "$profilePicUrl#ig_photo")
            put("count", entries.length())
            put("entries", entries)
            put("qualities", qualitiesArr)
        }
    }

    private fun extractInstagramPhotoFallbackJson(url: String): JSONObject? {
        val m = Regex("""/(?:p|reels?|tv)/([^/?#&]+)""").find(url) ?: return null
        val shortcode = m.groupValues[1]
        val conn = (URL("https://www.instagram.com/p/$shortcode/embed/captioned/").openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = 12000
            readTimeout = 12000
            setRequestProperty("User-Agent", igBrowserUa)
            setRequestProperty("Accept-Language", "en-US,en;q=0.9")
        }
        return try {
            if (conn.responseCode !in 200..299) return null
            val body = conn.inputStream.bufferedReader().use { it.readText() }
            val imgMatch = Regex("""EmbeddedMediaImage[^>]+src="([^"]+)"""").find(body) ?: return null
            val imgUrl = HtmlCompat.fromHtml(imgMatch.groupValues[1], HtmlCompat.FROM_HTML_MODE_LEGACY).toString()
            val userMatch = Regex("""class="UsernameText">([^<]+)<""").find(body)
            val uploader = userMatch?.let {
                HtmlCompat.fromHtml(it.groupValues[1].trim(), HtmlCompat.FROM_HTML_MODE_LEGACY).toString()
            } ?: "Instagram"

            JSONObject().apply {
                put("platform", "instagram")
                put("is_playlist", false)
                put("is_image", true)
                put("id", shortcode)
                put("title", "Instagram Fotoğrafı ($shortcode)")
                put("uploader", uploader)
                put("duration_text", "Fotoğraf")
                put("thumbnail", imgUrl)
                put("image_url", imgUrl)
                put("qualities", JSONArray().put("best"))
            }
        } catch (_: Exception) {
            null
        } finally {
            conn.disconnect()
        }
    }

    private fun performAnalyze(rawUrl: String) {
        val platformKey = detectPlatformKey(rawUrl)
        if (platformKey == null) {
            evalJs("window.onNativeAnalyzeError('Lütfen geçerli bir bağlantı girin.')")
            return
        }
        val url = normalizeInputUrl(rawUrl)

        lifecycleScope.launch(Dispatchers.IO) {
            try {
                if (platformKey == "instagram") {
                    val profUser = extractInstagramProfileUsername(url)
                    if (profUser != null) {
                        val profJson = extractInstagramProfileJson(profUser)
                            ?: throw IllegalStateException("@$profUser profili bulunamadı veya gizli.")
                        evalJs("window.onNativeAnalyzeResult(${profJson})")
                        return@launch
                    }
                }

                val rawDump = try {
                    val req = YoutubeDLRequest(url).apply {
                        addOption("--dump-single-json")
                        addOption("--flat-playlist")
                        addOption("--ignore-no-formats-error")
                        addOption("--no-warnings")
                    }
                    val resp = YoutubeDL.getInstance().execute(req) { _, _, _ -> }
                    val out = resp.out.trim()
                    val jsonLine = out.lineSequence().lastOrNull { it.trim().startsWith("{") } ?: out
                    JSONObject(jsonLine)
                } catch (e: Exception) {
                    if (platformKey == "instagram") {
                        val fb = extractInstagramPhotoFallbackJson(url)
                        if (fb != null) {
                            evalJs("window.onNativeAnalyzeResult($fb)")
                            return@launch
                        }
                    }
                    throw e
                }

                val isPlaylist = rawDump.optString("_type") == "playlist" || rawDump.has("entries")
                if (isPlaylist) {
                    val rawEntries = rawDump.optJSONArray("entries") ?: JSONArray()
                    val entriesArr = JSONArray()
                    for (i in 0 until rawEntries.length()) {
                        val entry = rawEntries.optJSONObject(i) ?: continue
                        val idx = entriesArr.length() + 1
                        val entryId = entry.optString("id", idx.toString())
                        var entryUrl = entry.optString("url").ifBlank { entry.optString("webpage_url") }
                        if (platformKey == "youtube") {
                            if (entryUrl.isNotBlank() && !entryUrl.startsWith("http")) {
                                entryUrl = "https://www.youtube.com/watch?v=$entryUrl"
                            }
                            if (entryUrl.isBlank()) {
                                entryUrl = "https://www.youtube.com/watch?v=$entryId"
                            }
                        }

                        val thumbs = entry.optJSONArray("thumbnails")
                        var thumb = if (thumbs != null && thumbs.length() > 0) {
                            thumbs.optJSONObject(thumbs.length() - 1)?.optString("url", "").orEmpty()
                        } else ""
                        if (thumb.isBlank()) thumb = entry.optString("thumbnail", "")
                        if (thumb.isBlank() && platformKey == "youtube" && entryId.isNotBlank()) {
                            thumb = "https://i.ytimg.com/vi/$entryId/hqdefault.jpg"
                        }

                        val eFormats = entry.optJSONArray("formats")
                        var hasVideoFormat = false
                        var lastVideoFormatUrl = ""
                        if (eFormats != null) {
                            for (fIdx in 0 until eFormats.length()) {
                                val fObj = eFormats.optJSONObject(fIdx) ?: continue
                                val fUrl = fObj.optString("url", "")
                                val vcodec = fObj.optString("vcodec", "none")
                                if (fUrl.isNotBlank() && vcodec != "none" && vcodec != "null") {
                                    hasVideoFormat = true
                                    lastVideoFormatUrl = fUrl
                                }
                            }
                        }

                        val durSec = entry.optInt("duration", 0)
                        val entryIsImage = platformKey == "instagram" && !hasVideoFormat && durSec <= 0 && thumb.isNotBlank()
                        if (entryIsImage) {
                            entryUrl = "$thumb#ig_photo"
                        } else if (platformKey == "instagram" && hasVideoFormat && !entryUrl.contains("instagram.com/")) {
                            entryUrl = lastVideoFormatUrl
                        }

                        entriesArr.put(
                            JSONObject().apply {
                                put("index", idx)
                                put("id", entryId)
                                put("title", entry.optString("title").ifBlank { "Öğe $idx" })
                                put("url", entryUrl.ifBlank { url })
                                put("is_image", entryIsImage)
                                put("duration", durSec)
                                put("duration_text", if (entryIsImage) "Fotoğraf" else formatDuration(durSec))
                                put("thumbnail", thumb)
                                put("uploader", entry.optString("uploader").ifBlank { entry.optString("channel", "") })
                            }
                        )
                    }

                    val firstThumb = if (entriesArr.length() > 0) {
                        entriesArr.optJSONObject(0)?.optString("thumbnail", "").orEmpty()
                    } else ""
                    val qualitiesArr = JSONArray().apply {
                        listOf("best", "1080", "720", "480", "360").forEach { put(it) }
                    }
                    val plJson = JSONObject().apply {
                        put("platform", platformKey)
                        put("is_playlist", true)
                        put("is_image", false)
                        put("title", rawDump.optString("title").ifBlank { "Çoklu Medya Listesi" })
                        put("uploader", rawDump.optString("uploader").ifBlank { rawDump.optString("channel", platformKey.uppercase()) })
                        put("thumbnail", rawDump.optString("thumbnail").ifBlank { firstThumb })
                        put("count", entriesArr.length())
                        put("entries", entriesArr)
                        put("qualities", qualitiesArr)
                    }
                    evalJs("window.onNativeAnalyzeResult($plJson)")
                    return@launch
                }

                val formatsArr = rawDump.optJSONArray("formats")
                val heights = mutableSetOf<Int>()
                var hasVideo = false
                if (formatsArr != null) {
                    for (i in 0 until formatsArr.length()) {
                        val f = formatsArr.optJSONObject(i) ?: continue
                        val fUrl = f.optString("url", "")
                        val vcodec = f.optString("vcodec", "none")
                        if (fUrl.isNotBlank() && vcodec != "none" && vcodec != "null") {
                            hasVideo = true
                            val h = f.optInt("height", 0)
                            if (h > 0) heights.add(h)
                        }
                    }
                }

                val thumbsArr = rawDump.optJSONArray("thumbnails")
                var bestThumb = if (thumbsArr != null && thumbsArr.length() > 0) {
                    thumbsArr.optJSONObject(thumbsArr.length() - 1)?.optString("url", "").orEmpty()
                } else ""
                if (bestThumb.isBlank()) bestThumb = rawDump.optString("thumbnail", "")

                if (!hasVideo && rawDump.optString("url", "").isBlank()) {
                    if (platformKey == "instagram" && bestThumb.isBlank()) {
                        val fb = extractInstagramPhotoFallbackJson(url)
                        if (fb != null) {
                            evalJs("window.onNativeAnalyzeResult($fb)")
                            return@launch
                        }
                    }
                    if (bestThumb.isNotBlank()) {
                        val imgResult = JSONObject().apply {
                            put("platform", platformKey)
                            put("is_playlist", false)
                            put("is_image", true)
                            put("id", rawDump.optString("id", ""))
                            put("title", rawDump.optString("title").ifBlank { "Instagram Fotoğrafı" })
                            put("uploader", rawDump.optString("uploader").ifBlank { "Instagram" })
                            put("duration_text", "Fotoğraf")
                            put("thumbnail", bestThumb)
                            put("image_url", bestThumb)
                            put("qualities", JSONArray().put("best"))
                        }
                        evalJs("window.onNativeAnalyzeResult($imgResult)")
                        return@launch
                    }
                }

                val standard = listOf(2160, 1440, 1080, 720, 480, 360)
                val matched = standard.filter { h -> heights.any { it >= h } }.map { it.toString() }
                val qualities = if (matched.isNotEmpty()) listOf("best") + matched else listOf("best", "1080", "720", "480", "360")
                val qualitiesArr = JSONArray().apply { qualities.forEach { put(it) } }
                val durSec = rawDump.optInt("duration", 0)

                val resultJson = JSONObject().apply {
                    put("platform", platformKey)
                    put("is_playlist", false)
                    put("is_image", false)
                    put("id", rawDump.optString("id", ""))
                    put("title", rawDump.optString("title").ifBlank { "Video" })
                    put("uploader", rawDump.optString("uploader").ifBlank { rawDump.optString("channel", platformKey.uppercase()) })
                    put("duration", durSec)
                    put("duration_text", formatDuration(durSec))
                    put("thumbnail", bestThumb)
                    put("qualities", qualitiesArr)
                }
                evalJs("window.onNativeAnalyzeResult($resultJson)")
            } catch (e: Exception) {
                val errMsg = "Bilgi alınamadı: ${e.localizedMessage ?: "Bilinmeyen hata"}"
                evalJs("window.onNativeAnalyzeError(${JSONObject.quote(errMsg)})")
            }
        }
    }

    private fun sendDownloadProgress(
        status: String,
        statusText: String,
        progress: Float,
        title: String,
        metaText: String,
        currentItem: Int = 1,
        totalItems: Int = 1,
        error: String? = null
    ) {
        val obj = JSONObject().apply {
            put("status", status)
            put("status_text", statusText)
            put("progress", progress)
            put("title", title)
            put("meta_text", metaText)
            put("current_item", currentItem)
            put("total_items", totalItems)
            if (error != null) put("error", error)
        }
        evalJs("window.onNativeDownloadProgress($obj)")
    }

    private fun sendDownloadError(errorMsg: String) {
        sendDownloadProgress(
            status = "error",
            statusText = "Hata oluştu",
            progress = 0f,
            title = "",
            metaText = "-",
            error = errorMsg
        )
    }

    private fun downloadPhotoToFile(rawImgUrl: String, destDir: File, baseTitle: String, idx: Int): File {
        val cleanImgUrl = rawImgUrl.substringBefore("#")
        val safeName = baseTitle
            .replace(Regex("""[<>:"/\\|?*\x00-\x1f]"""), "_")
            .trim()
            .take(80)
            .ifBlank { "puretube_foto" }
        val photoFile = File(destDir, "${safeName}_$idx.jpg")
        val conn = (URL(cleanImgUrl).openConnection() as HttpURLConnection).apply {
            connectTimeout = 15000
            readTimeout = 20000
            setRequestProperty("User-Agent", igBrowserUa)
            setRequestProperty("Referer", "https://www.instagram.com/")
        }
        try {
            if (conn.responseCode !in 200..299) {
                throw IllegalStateException("Fotoğraf indirilemedi (HTTP ${conn.responseCode}).")
            }
            conn.inputStream.use { input ->
                photoFile.outputStream().use { out -> input.copyTo(out) }
            }
        } finally {
            conn.disconnect()
        }
        return photoFile
    }

    private fun executeNativeDownload(payloadJson: String) {
        val payload = try {
            JSONObject(payloadJson)
        } catch (_: Exception) {
            sendDownloadError("Geçersiz indirme isteği.")
            return
        }

        val mainUrl = normalizeInputUrl(payload.optString("url", ""))
        val formatType = payload.optString("format_type", "mp4")
        val quality = payload.optString("quality", "1080")
        val title = payload.optString("title", "puretube_medya")
        val selectedArr = payload.optJSONArray("selected_urls")
        val targets = mutableListOf<String>()
        if (selectedArr != null && selectedArr.length() > 0) {
            for (i in 0 until selectedArr.length()) {
                val u = selectedArr.optString(i, "")
                if (u.isNotBlank()) targets.add(u)
            }
        } else if (mainUrl.isNotBlank()) {
            targets.add(mainUrl)
        }

        if (targets.isEmpty()) {
            sendDownloadError("İndirilecek bağlantı bulunamadı.")
            return
        }

        val workDir = File(cacheDir, "puretube_work").apply {
            deleteRecursively()
            mkdirs()
        }

        (application as PureTubeApp).appScope.launch {
            try {
                val totalItems = targets.size
                var lastSavedPath = ""

                targets.forEachIndexed { index, targetUrl ->
                    val step = index + 1
                    val itemDir = File(workDir, "item_$step").apply { mkdirs() }
                    val isPhotoTarget = targetUrl.endsWith("#ig_photo") ||
                        formatType == "jpg" ||
                        Regex("""^https?://[^\s/]*\.(cdninstagram\.com|fbcdn\.net)/.+""", RegexOption.IGNORE_CASE).matches(targetUrl)

                    if (isPhotoTarget) {
                        sendDownloadProgress(
                            status = "downloading",
                            statusText = "Fotoğraf indiriliyor...",
                            progress = ((index.toFloat() / totalItems) * 100f),
                            title = title,
                            metaText = "Öğe $step / $totalItems",
                            currentItem = step,
                            totalItems = totalItems
                        )
                        val resolvedImgUrl = if (targetUrl.endsWith("#ig_photo") ||
                            targetUrl.contains("cdninstagram.com") ||
                            targetUrl.contains("fbcdn.net")
                        ) {
                            targetUrl.substringBefore("#")
                        } else {
                            val fb = extractInstagramPhotoFallbackJson(targetUrl)
                            fb?.optString("image_url", "").orEmpty().ifBlank {
                                val info = YoutubeDL.getInstance().getInfo(
                                    YoutubeDLRequest(targetUrl).apply { addOption("--ignore-no-formats-error") }
                                )
                                info.thumbnails?.lastOrNull()?.url ?: info.thumbnail.orEmpty()
                            }
                        }
                        if (resolvedImgUrl.isBlank()) {
                            throw IllegalStateException("Fotoğraf bağlantısı çözümlenemedi.")
                        }
                        val photoFile = downloadPhotoToFile(resolvedImgUrl, itemDir, title, step)
                        lastSavedPath = saveToDownloads(photoFile)
                    } else {
                        val request = YoutubeDLRequest(targetUrl).apply {
                            addOption("-o", File(itemDir, "%(title).100s.%(ext)s").absolutePath)
                            addOption("--no-playlist")
                            if (formatType == "mp3") {
                                addOption("-x")
                                addOption("--audio-format", "mp3")
                                val br = if (quality in listOf("320", "192", "128")) quality else "192"
                                addOption("--audio-quality", "${br}K")
                            } else {
                                val fmt = if (quality == "best") {
                                    "bestvideo[vcodec~='^(avc|h264)'][ext=mp4]+bestaudio[ext=m4a]/best[vcodec~='^(avc|h264)'][ext=mp4]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best[ext=mp4]/best"
                                } else {
                                    "bestvideo[height<=$quality][vcodec~='^(avc|h264)'][ext=mp4]+bestaudio[ext=m4a]/best[height<=$quality][vcodec~='^(avc|h264)'][ext=mp4]/bestvideo[height<=$quality][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<=$quality]+bestaudio/best[height<=$quality][ext=mp4]/best[height<=$quality]/best"
                                }
                                addOption("-f", fmt)
                                addOption("--merge-output-format", "mp4")
                                addOption("--use-postprocessor", "FFmpegCopyStream")
                                addOption(
                                    "--postprocessor-args",
                                    "CopyStream:-c:a aac -b:a 128k -ar 44100 -af aresample=async=1 -avoid_negative_ts make_zero -movflags +faststart"
                                )
                            }
                        }

                        YoutubeDL.getInstance().execute(request) { itemProgress, etaInSeconds, _ ->
                            val clampedItem = itemProgress.coerceIn(0f, 100f)
                            val overall = (((index) + (clampedItem / 100f)) / totalItems) * 100f
                            val statusTxt = if (clampedItem >= 99f) "Ses/Video birleştiriliyor..." else "İndiriliyor..."
                            val metaTxt = if (etaInSeconds >= 0) "Kalan süre: ${etaInSeconds}s" else "Kalan süre: -"
                            sendDownloadProgress(
                                status = if (clampedItem >= 99f) "processing" else "downloading",
                                statusText = statusTxt,
                                progress = overall,
                                title = title,
                                metaText = metaTxt,
                                currentItem = step,
                                totalItems = totalItems
                            )
                        }

                        val downloadedFile = itemDir.listFiles()?.firstOrNull { it.isFile }
                            ?: throw IllegalStateException("İndirilen dosya bulunamadı.")
                        lastSavedPath = saveToDownloads(downloadedFile)
                    }
                }

                workDir.deleteRecursively()
                sendDownloadProgress(
                    status = "completed",
                    statusText = "Telefona İndirildi! (${targets.size} dosya)",
                    progress = 100f,
                    title = title,
                    metaText = "Kaydedildi: $lastSavedPath",
                    currentItem = totalItems,
                    totalItems = totalItems
                )
                withContext(Dispatchers.Main) {
                    Toast.makeText(
                        applicationContext,
                        "İndirilenler (Downloads) klasörüne kaydedildi!",
                        Toast.LENGTH_LONG
                    ).show()
                }
            } catch (e: Exception) {
                workDir.deleteRecursively()
                sendDownloadError("İndirme hatası: ${e.localizedMessage ?: "Bilinmeyen hata"}")
            }
        }
    }

    private fun saveToDownloads(sourceFile: File): String {
        val ext = sourceFile.extension.lowercase()
        val mimeType = when (ext) {
            "mp3" -> "audio/mpeg"
            "m4a" -> "audio/mp4"
            "jpg", "jpeg" -> "image/jpeg"
            "png" -> "image/png"
            else -> "video/mp4"
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val resolver = applicationContext.contentResolver
            val contentValues = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, sourceFile.name)
                put(MediaStore.Downloads.MIME_TYPE, mimeType)
                put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/PureTube")
                put(MediaStore.Downloads.IS_PENDING, 1)
            }

            val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, contentValues)
                ?: throw IllegalStateException("MediaStore kaydı oluşturulamadı.")

            resolver.openOutputStream(uri)?.use { outStream ->
                sourceFile.inputStream().use { inStream ->
                    inStream.copyTo(outStream)
                }
            }

            contentValues.clear()
            contentValues.put(MediaStore.Downloads.IS_PENDING, 0)
            resolver.update(uri, contentValues, null, null)
            return "Download/PureTube/${sourceFile.name}"
        } else {
            @Suppress("DEPRECATION")
            val downloadsDir = File(
                Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS),
                "PureTube"
            ).apply { mkdirs() }

            val targetFile = File(downloadsDir, sourceFile.name)
            sourceFile.copyTo(targetFile, overwrite = true)
            MediaScannerConnection.scanFile(
                applicationContext,
                arrayOf(targetFile.absolutePath),
                arrayOf(mimeType),
                null
            )
            return targetFile.absolutePath
        }
    }
}
