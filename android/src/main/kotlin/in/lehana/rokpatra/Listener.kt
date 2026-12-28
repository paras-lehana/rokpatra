package `in`.lehana.rokpatra

import android.Manifest.permission.RECORD_AUDIO
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.os.Build
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognitionSupport
import android.speech.RecognitionSupportCallback
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import org.json.JSONArray
import org.json.JSONObject

/**
 * Speech to text with the phone's own recognisers. The one that works without a network is used when it has the
 * language; otherwise the general one, which may use the network. The "ready" event says which one is listening.
 * Every start ends with exactly one "done" or "fail" event.
 */
class Listener(private val activity: Activity, private val send: (JSONObject) -> Unit) {
    private val hasGeneral = SpeechRecognizer.isRecognitionAvailable(activity)
    private val hasOnDevice = Build.VERSION.SDK_INT >= 33 && SpeechRecognizer.isOnDeviceRecognitionAvailable(activity)
    val available = hasGeneral || hasOnDevice

    private var id = 0 // 0 means nobody is waiting for an answer
    private var lang = ""

    /** Closed together at the end: both kinds can be one service, and closing the first would then cut off the second. */
    private val recognizers = mutableListOf<SpeechRecognizer>()

    fun start(id: Int, lang: String) {
        stop()
        this.id = id
        this.lang = lang
        when {
            !available -> fail("not-available")
            activity.checkSelfPermission(RECORD_AUDIO) == PERMISSION_GRANTED -> begin()
            else -> activity.requestPermissions(arrayOf(RECORD_AUDIO), MICROPHONE_REQUEST)
        }
    }

    /** The person answered the microphone question. */
    fun onPermission(granted: Boolean) {
        if (id == 0) return
        if (granted) begin() else fail("not-allowed")
    }

    fun stop() {
        if (id != 0) fail("stopped")
    }

    /** Asks which languages are installed first: without the language, some phones quietly listen in English. */
    private fun begin() {
        if (!hasOnDevice || Build.VERSION.SDK_INT < 33) return openGeneral()
        val mine = id
        val local = SpeechRecognizer.createOnDeviceSpeechRecognizer(activity).also(recognizers::add)
        local.checkRecognitionSupport(request(), activity.mainExecutor, object : RecognitionSupportCallback {
            override fun onSupportResult(support: RecognitionSupport) {
                if (mine != id) return
                val installed = support.installedOnDeviceLanguages.any { it.equals(lang, ignoreCase = true) }
                if (installed) open(local, onDevice = true) else openGeneral()
            }

            override fun onError(error: Int) {
                if (mine == id) openGeneral()
            }
        })
    }

    private fun openGeneral() {
        if (!hasGeneral) return fail("no-language")
        open(SpeechRecognizer.createSpeechRecognizer(activity).also(recognizers::add), onDevice = false)
    }

    private fun open(chosen: SpeechRecognizer, onDevice: Boolean) {
        chosen.setRecognitionListener(Events(id, onDevice))
        chosen.startListening(request())
    }

    private fun request() = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
        .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        .putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang)
        .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
        .putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
        .putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 5)

    private fun fail(reason: String) = finish(event("fail").put("reason", reason))

    private fun finish(last: JSONObject) {
        id = 0
        recognizers.forEach { it.destroy() }
        recognizers.clear()
        send(last)
    }

    private fun event(state: String) = JSONObject().put("type", "listen").put("id", id).put("state", state)

    private inner class Events(private val mine: Int, private val onDevice: Boolean) : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) {
            if (mine == id) send(event("ready").put("onDevice", onDevice))
        }

        override fun onPartialResults(results: Bundle?) {
            val text = guesses(results).firstOrNull() ?: return
            if (mine == id) send(event("partial").put("text", text))
        }

        override fun onResults(results: Bundle?) {
            if (mine != id) return
            val all = guesses(results)
            if (all.isEmpty()) fail("no-speech")
            else finish(event("done").put("text", all.first()).put("others", JSONArray(all.drop(1))))
        }

        override fun onError(error: Int) {
            if (mine != id) return
            fail(
                when (error) {
                    SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "no-speech"
                    SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "not-allowed"
                    SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT,
                    SpeechRecognizer.ERROR_SERVER -> "network"
                    SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED,
                    SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE -> "no-language"
                    else -> "error"
                }
            )
        }

        private fun guesses(results: Bundle?) =
            results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION).orEmpty().filter { it.isNotBlank() }

        override fun onBeginningOfSpeech() = Unit
        override fun onRmsChanged(rmsdB: Float) = Unit
        override fun onBufferReceived(buffer: ByteArray?) = Unit
        override fun onEndOfSpeech() = Unit
        override fun onEvent(eventType: Int, params: Bundle?) = Unit
    }

    companion object {
        const val MICROPHONE_REQUEST = 1
    }
}
