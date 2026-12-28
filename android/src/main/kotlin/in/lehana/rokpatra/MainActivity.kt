package `in`.lehana.rokpatra

import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowInsets
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.LinearLayout
import android.widget.LinearLayout.LayoutParams.MATCH_PARENT
import android.widget.Toast
import android.window.OnBackInvokedDispatcher

/** One screen: the bundled app/ page in a web view, with colour behind the phone's own bars. */
class MainActivity : Activity() {
    private lateinit var web: WebView
    private lateinit var bridge: Bridge

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (webViewVersion() < OLDEST_WEB_VIEW) return explainOldWebView()

        web = WebView(this).apply {
            setBackgroundColor(getColor(R.color.carbon))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            settings.mediaPlaybackRequiresUserGesture = false // recorded parts of an answer play one after another
            webViewClient = Page(AppFiles(assets))
        }
        bridge = Bridge(this, web)
        web.addJavascriptInterface(bridge, "RokPatraNative")
        setContentView(aroundBars(web))
        if (Build.VERSION.SDK_INT >= 33) {
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, ::goBack)
        }
        if (savedInstanceState == null || web.restoreState(savedInstanceState) == null) web.loadUrl(AppFiles.START)
    }

    /** From Android 15 the page is drawn under the status bar, the navigation bar and the keyboard. Keep it clear of them. */
    private fun aroundBars(page: View): View {
        val top = View(this).apply { setBackgroundColor(getColor(R.color.carbon)) }
        val bottom = View(this).apply { setBackgroundColor(getColor(R.color.sheet)) }
        val column = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(top, MATCH_PARENT, 0)
            addView(page, LinearLayout.LayoutParams(MATCH_PARENT, 0, 1f))
            addView(bottom, MATCH_PARENT, 0)
        }
        if (Build.VERSION.SDK_INT >= 35) column.setOnApplyWindowInsetsListener { _, insets ->
            val bars = insets.getInsets(
                WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout() or WindowInsets.Type.ime()
            )
            top.layoutParams = top.layoutParams.apply { height = bars.top }
            bottom.layoutParams = bottom.layoutParams.apply { height = bars.bottom }
            column.setPadding(bars.left, 0, bars.right, 0)
            WindowInsets.CONSUMED
        }
        return column
    }

    /** Back closes an open dialog, then goes back inside the app, then leaves it. */
    private fun goBack() = web.evaluateJavascript(CLOSE_DIALOG) { closed ->
        when {
            closed == "true" -> Unit
            web.canGoBack() -> web.goBack()
            else -> finish()
        }
    }

    @SuppressLint("GestureBackNavigation") // Android 16 uses the callback registered in onCreate
    @Deprecated("Still used by Android 15 and older")
    override fun onBackPressed() = goBack()

    override fun onRequestPermissionsResult(code: Int, permissions: Array<out String>, results: IntArray) {
        if (code == Listener.MICROPHONE_REQUEST) bridge.listener.onPermission(results.firstOrNull() == PERMISSION_GRANTED)
    }

    override fun onSaveInstanceState(state: Bundle) {
        super.onSaveInstanceState(state)
        if (::web.isInitialized) web.saveState(state)
    }

    override fun onStop() {
        super.onStop()
        if (!::bridge.isInitialized) return
        bridge.listener.stop()
        bridge.speaker.stop()
    }

    override fun onDestroy() {
        super.onDestroy()
        if (!::bridge.isInitialized) return
        bridge.speaker.close()
        web.destroy()
    }

    private fun webViewVersion() =
        WebView.getCurrentWebViewPackage()?.versionName?.substringBefore('.')?.toIntOrNull() ?: 0

    private fun explainOldWebView() {
        AlertDialog.Builder(this).setMessage(R.string.old_web_view)
            .setPositiveButton(android.R.string.ok, null)
            .setOnDismissListener { finish() }
            .show()
    }

    private fun openInBrowser(url: Uri) = try {
        startActivity(Intent(Intent.ACTION_VIEW, url).addCategory(Intent.CATEGORY_BROWSABLE))
    } catch (_: ActivityNotFoundException) {
        Toast.makeText(this, R.string.no_browser, Toast.LENGTH_LONG).show()
    }

    private inner class Page(private val files: AppFiles) : WebViewClient() {
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest) = files.answer(request)

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (AppFiles.isOurs(request.url)) return false
            if (request.url.scheme == "https") openInBrowser(request.url)
            return true
        }

        /** Phones with little memory may end the page's process. Start again on the same page instead of closing. */
        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            recreate()
            return true
        }
    }

    private companion object {
        const val OLDEST_WEB_VIEW = 93 // the page uses Object.hasOwn and top-level await
        const val CLOSE_DIALOG = "(() => { const d = document.querySelector('dialog[open]'); d?.close(); return !!d; })()"
    }
}
