package `in`.lehana.rokpatra

import android.app.Activity
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import org.json.JSONObject
import java.util.Locale
import java.util.MissingResourceException

/**
 * Reads text aloud with the phone's own voice. Only voices that are already on the phone are used, so the text never
 * leaves it. When there is none for the language the page hears "no-voice" instead of silence or a wrong accent.
 * Android may end the engine at any moment to save memory, so a lost engine is connected again on the next start.
 * Every start ends with exactly one "done" or "fail" event.
 */
class Speaker(private val activity: Activity, private val send: (JSONObject) -> Unit) {
    private class Job(val id: Int, val text: String, val lang: String)

    private var job: Job? = null
    private var engine: TextToSpeech? = null
    private var connecting = false
    private val main = Handler(Looper.getMainLooper())

    fun start(id: Int, text: String, lang: String) {
        stop()
        job = Job(id, text, lang)
        when {
            connecting -> Unit // onEngine reads the newest job
            connected() -> say()
            else -> connect()
        }
    }

    fun stop() {
        val old = job ?: return
        engine?.stop()
        end(old.id, "fail", "stopped")
    }

    fun close() {
        engine?.shutdown()
    }

    /** The list of voices is null when there is no engine behind the object any more. */
    private fun connected() = engine?.voices != null

    private fun connect() {
        connecting = true
        engine?.shutdown()
        // Posted, because without any engine Android answers before the constructor has returned.
        engine = TextToSpeech(activity) { status -> main.post { onEngine(status) } }
    }

    private fun onEngine(status: Int) {
        connecting = false
        if (status == TextToSpeech.SUCCESS) {
            engine?.setOnUtteranceProgressListener(progress)
            say()
        } else {
            val none = engine?.engines.isNullOrEmpty()
            job?.let { end(it.id, "fail", if (none) "no-voice" else "error") }
        }
    }

    private fun say() {
        val tts = engine ?: return
        val now = job ?: return
        val voices = tts.voices ?: return end(now.id, "fail", "error")
        val voice = bestVoice(voices, Locale.forLanguageTag(now.lang)) ?: return end(now.id, "fail", "no-voice")
        tts.setSpeechRate(SPEED)
        val started = tts.setVoice(voice) == TextToSpeech.SUCCESS &&
            tts.speak(now.text, TextToSpeech.QUEUE_FLUSH, null, now.id.toString()) == TextToSpeech.SUCCESS
        if (started) watch(now) else end(now.id, "fail", "error")
    }

    /** An engine that is ended while it reads never says so. */
    private fun watch(now: Job) {
        main.postDelayed({
            when {
                job !== now -> Unit
                connected() -> watch(now)
                else -> end(now.id, "fail", "error")
            }
        }, WATCH_MS)
    }

    private fun bestVoice(voices: Set<Voice>, wanted: Locale) = voices
        .filter { iso3(it.locale) == iso3(wanted) && !it.isNetworkConnectionRequired }
        .filter { KEY_FEATURE_NOT_INSTALLED !in it.features }
        .maxWithOrNull(compareBy({ it.locale.country in INDIA }, { it.quality }))

    /** Engines write the language as "hi" or "hin"; this makes both the same. */
    private fun iso3(locale: Locale) = try {
        locale.isO3Language
    } catch (_: MissingResourceException) {
        locale.language
    }

    private fun end(id: Int, state: String, reason: String? = null) {
        if (job?.id != id) return
        job = null
        send(event(id, state).putOpt("reason", reason))
    }

    private fun event(id: Int, state: String) = JSONObject().put("type", "speak").put("id", id).put("state", state)

    private val progress = object : UtteranceProgressListener() {
        override fun onStart(utteranceId: String) = activity.runOnUiThread {
            if (job?.id == utteranceId.toInt()) send(event(utteranceId.toInt(), "start"))
        }

        override fun onDone(utteranceId: String) = activity.runOnUiThread { end(utteranceId.toInt(), "done") }

        @Deprecated("Android still calls this one on old engines")
        override fun onError(utteranceId: String) = activity.runOnUiThread { end(utteranceId.toInt(), "fail", "error") }
    }

    private companion object {
        const val SPEED = 0.92f // the same as app/speak.js
        const val WATCH_MS = 2000L
        val INDIA = setOf("IN", "IND")
    }
}
