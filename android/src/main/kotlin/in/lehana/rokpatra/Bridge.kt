package `in`.lehana.rokpatra

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.webkit.JavascriptInterface
import android.webkit.WebView
import org.json.JSONObject
import java.util.concurrent.atomic.AtomicInteger

/**
 * What the page sees as window.RokPatraNative. The calls and events are described in BRIDGE.md.
 * The page calls these on a background thread; all work moves to the main thread first.
 */
class Bridge(private val activity: Activity, private val web: WebView) {
    val listener = Listener(activity, ::send)
    val speaker = Speaker(activity, ::send)
    private val lastId = AtomicInteger()

    @JavascriptInterface
    fun listen(lang: String): Int = lastId.incrementAndGet().also { id -> fromOurPage { listener.start(id, lang) } }

    @JavascriptInterface
    fun stopListening() = fromOurPage { listener.stop() }

    @JavascriptInterface
    fun speak(text: String, lang: String): Int =
        lastId.incrementAndGet().also { id -> fromOurPage { speaker.start(id, text, lang) } }

    @JavascriptInterface
    fun stopSpeaking() = fromOurPage { speaker.stop() }

    @JavascriptInterface
    fun share(text: String) {
        require(text.length <= LONGEST_SHARE) // an error in the page; far longer texts hang the share sheet or end the app
        fromOurPage {
            val message = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)
            activity.startActivity(Intent.createChooser(message, null))
        }
    }

    @JavascriptInterface
    fun appInfo(): String = JSONObject()
        .put("version", activity.packageManager.getPackageInfo(activity.packageName, 0).versionName)
        .put("android", Build.VERSION.SDK_INT)
        .put("canListen", listener.available)
        .toString()

    private fun fromOurPage(work: () -> Unit) = activity.runOnUiThread {
        if (AppFiles.isOurs(Uri.parse(web.url.orEmpty()))) work()
    }

    private fun send(event: JSONObject) {
        web.evaluateJavascript("window.onRokPatraNative?.(${JSONObject.quote(event.toString())})", null)
    }

    private companion object {
        const val LONGEST_SHARE = 10_000
    }
}
