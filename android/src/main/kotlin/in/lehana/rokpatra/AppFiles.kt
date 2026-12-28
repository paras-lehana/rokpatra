package `in`.lehana.rokpatra

import android.content.res.AssetManager
import android.net.Uri
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import java.io.ByteArrayInputStream
import java.io.IOException
import java.io.InputStream

/**
 * Serves the app/ folder inside the APK as if it were a website, so modules and fetch work as they do online.
 * ".invalid" is reserved and can never be a real site, so a missed request goes nowhere.
 */
class AppFiles(private val assets: AssetManager) {

    fun answer(request: WebResourceRequest): WebResourceResponse {
        if (!isOurs(request.url)) return reply(403, "Blocked", "text/plain")
        val path = request.url.path.orEmpty().trim('/').ifEmpty { "index.html" }
        return try {
            reply(200, "OK", typeOf(path), assets.open("app/$path"))
        } catch (_: IOException) {
            reply(404, "Not found", "text/plain")
        }
    }

    private fun reply(status: Int, reason: String, type: String, body: InputStream = ByteArrayInputStream(ByteArray(0))) =
        WebResourceResponse(type, "utf-8", status, reason, mapOf("Cache-Control" to "no-store"), body)

    private fun typeOf(path: String) = when (path.substringAfterLast('.')) {
        "html" -> "text/html"
        "js" -> "text/javascript"
        "css" -> "text/css"
        "json" -> "application/json"
        "webmanifest" -> "application/manifest+json"
        "svg" -> "image/svg+xml"
        "png" -> "image/png"
        "webp" -> "image/webp"
        "woff2" -> "font/woff2"
        "mp3" -> "audio/mpeg"
        else -> "application/octet-stream"
    }

    companion object {
        private const val HOST = "rokpatra.invalid"
        const val START = "https://$HOST/"

        fun isOurs(url: Uri) = url.scheme == "https" && url.authority == HOST
    }
}
