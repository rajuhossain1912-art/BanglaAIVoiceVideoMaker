// PR build validation trigger: keep this comment while CI verifies the UI changes.
package com.rajuhossain.banglaaivoicevideomaker

import com.rajuhossain.banglaaivoicemaker.BuildConfig

import android.Manifest
import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.MediaMetadataRetriever
import android.media.MediaPlayer
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.ToneGenerator
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import android.os.Bundle
import org.json.JSONArray
import java.util.Locale
import android.speech.tts.TextToSpeech
import android.speech.RecognizerIntent
import android.os.Environment
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.content.ContextCompat
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(
                colorScheme = lightColorScheme(
                    primary = Color(0xFF176B5B),
                    secondary = Color(0xFF4C7168),
                    background = Color(0xFFF5F8F7),
                    surface = Color(0xFFFFFFFF)
                )
            ) {
                Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) { VideoMakerScreen() }
            }
        }
    }
}

@Composable
private fun VideoMakerScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var script by remember { mutableStateOf("") }
    var topic by remember { mutableStateOf("") }
    var audioUri by remember { mutableStateOf<Uri?>(null) }
    var audioName by remember { mutableStateOf("") }
    var mode by remember { mutableStateOf("auto") }
    val voicePreferences = remember(context) { context.getSharedPreferences("voice_preferences", Context.MODE_PRIVATE) }
    var selectedVoiceMode by remember { mutableStateOf(voicePreferences.getString("voice_mode", "auto") ?: "auto") }
    var selectedVoice1 by remember { mutableStateOf(voicePreferences.getString("voice_1_voice", voicePreferences.getString("male_voice", "bn-BD-PradeepNeural")) ?: "bn-BD-PradeepNeural") }
    var selectedVoice2 by remember { mutableStateOf(voicePreferences.getString("voice_2_voice", voicePreferences.getString("female_voice", "bn-BD-NabanitaNeural")) ?: "bn-BD-NabanitaNeural") }
    var cloneConsent by remember { mutableStateOf(false) }
    var captionOffset by remember { mutableStateOf(context.getSharedPreferences("video_settings", Context.MODE_PRIVATE).getFloat("caption_offset", 0f)) }
    var sceneInterval by remember { mutableStateOf(context.getSharedPreferences("video_settings", Context.MODE_PRIVATE).getInt("scene_interval", 3)) }
    var announceProgress by remember { mutableStateOf(context.getSharedPreferences("video_settings", Context.MODE_PRIVATE).getBoolean("announce_progress", true)) }
    var showSettings by remember { mutableStateOf(false) }
    var serverStatus by remember { mutableStateOf("সার্ভারের সংযোগ এখনো পরীক্ষা করা হয়নি।") }
    var serverCheckRunning by remember { mutableStateOf(false) }
    var hasSavedVoiceProfile by remember { mutableStateOf(File(context.filesDir, "voice_profile_sample").exists()) }
    var isRecording by remember { mutableStateOf(false) }
    DisposableEffect(isRecording) {
        val window = (context as? ComponentActivity)?.window
        if (isRecording) {
            window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        } else {
            window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
        onDispose {
            window?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
    }

    var recordingStartedAt by remember { mutableLongStateOf(0L) }
    var autoStopTriggered by remember { mutableStateOf(false) }
    var recorder by remember { mutableStateOf<PcmVoiceRecorder?>(null) }
    var recordingSecondsRemaining by remember { mutableIntStateOf(120) }
    var recordingFile by remember { mutableStateOf<File?>(null) }
    var previewFile by remember { mutableStateOf(File(context.cacheDir, "voice_recording_preview.wav").takeIf { it.exists() && it.length() > 1000L }) }
    var previewPlayer by remember { mutableStateOf<MediaPlayer?>(null) }
    var previewPlaying by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("অনলাইন সার্ভার যুক্ত হলে এখানে ভিডিও তৈরির অবস্থা দেখা যাবে।") }
    var progress by remember { mutableStateOf(0) }
    var online by remember { mutableStateOf(isInternetAvailable(context)) }
    var running by remember { mutableStateOf(false) }
    var downloadPath by remember { mutableStateOf("") }
    var currentJobId by remember { mutableStateOf("") }
    var reportRunning by remember { mutableStateOf(false) }
    var reportText by remember { mutableStateOf("") }
    val videoJobPreferences = remember(context) { context.getSharedPreferences("video_jobs", Context.MODE_PRIVATE) }

    var chatInput by remember { mutableStateOf("") }
    var chatBusy by remember { mutableStateOf(false) }
    val chatMemoryPreferences = remember(context) {
        context.getSharedPreferences("ai_chat_memory", Context.MODE_PRIVATE)
    }
    val chatMessages = remember(context) {
        mutableStateListOf<String>().apply {
            val saved = chatMemoryPreferences.getString("messages", "[]").orEmpty()
            runCatching { JSONArray(saved) }.getOrNull()?.let { history ->
                for (index in 0 until minOf(history.length(), 40)) {
                    history.optString(index).takeIf { it.isNotBlank() }?.let(::add)
                }
            }
        }
    }
    var speechOutput by remember { mutableStateOf<TextToSpeech?>(null) }
    fun saveChatMemory() {
        while (chatMessages.size > 40) chatMessages.removeAt(0)
        val history = JSONArray()
        chatMessages.forEach(history::put)
        chatMemoryPreferences.edit().putString("messages", history.toString()).apply()
    }
    fun clearChatMemory() {
        chatMessages.clear()
        chatMemoryPreferences.edit().remove("messages").apply()
        speechOutput?.stop()
    }
    DisposableEffect(context) {
        val engine = TextToSpeech(context) { result ->
            if (result == TextToSpeech.SUCCESS) {
                status = "বাংলা কণ্ঠে উত্তর দেওয়ার ব্যবস্থা প্রস্তুত।"
            }
        }
        speechOutput = engine
        onDispose {
            engine.stop()
            engine.shutdown()
            speechOutput = null
        }
    }
    val speechInputLauncher = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val spoken = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull().orEmpty()
        if (result.resultCode == android.app.Activity.RESULT_OK && spoken.isNotBlank()) chatInput = spoken
        else if (spoken.isBlank()) status = "কথা বোঝা যায়নি। আবার মাইক্রোফোনে বলুন অথবা লিখুন।"
    }
    val speechPermissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) {
            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, "bn-BD")
                putExtra(RecognizerIntent.EXTRA_PROMPT, "আপনার কথা বলুন")
            }
            runCatching { speechInputLauncher.launch(intent) }
                .onFailure { status = "এই ফোনে বাংলা Speech Recognition চালু করা যায়নি।" }
        } else status = "কথা শুনতে মাইক্রোফোনের অনুমতি প্রয়োজন।"
    }
    fun sendChat() {
        val message = chatInput.trim()
        if (message.isBlank() || chatBusy) return
        chatInput = ""
        chatMessages.add("আপনি: " + message)
        saveChatMemory()
        chatBusy = true
        scope.launch {
            try {
                val answer = withContext(Dispatchers.IO) {
                    sendChatMessage(BuildConfig.API_BASE_URL, chatMessages.toList().takeLast(10))
                }
                chatMessages.add("এআই: " + answer)
                saveChatMemory()
                speechOutput?.let { tts ->
                    val languageResult = tts.setLanguage(Locale.forLanguageTag("bn-BD"))
                    if (languageResult >= TextToSpeech.LANG_AVAILABLE) tts.speak(answer, TextToSpeech.QUEUE_FLUSH, null, "bangla-ai-chat")
                }
            } catch (error: Exception) {
                chatMessages.add("সমস্যা: " + (error.message ?: "এখন উত্তর পাওয়া যায়নি।"))
                saveChatMemory()
            } finally {
                chatBusy = false
            }
        }
    }

    // Recover polling after Activity recreation or Android process restart.
    LaunchedEffect(Unit) {
        val savedJobId = videoJobPreferences.getString("active_job_id", "").orEmpty()
        if (savedJobId.matches(Regex("[a-fA-F0-9]{16,64}"))) {
            running = true
            currentJobId = savedJobId
            status = "আগের ভিডিও তৈরির কাজের অবস্থা আবার খোঁজা হচ্ছে।"
            runCatching {
                ContextCompat.startForegroundService(context, Intent(context, VideoWorkService::class.java).setAction(VideoWorkService.ACTION_START))
            }
            try {
                val info = awaitVideoJob(BuildConfig.API_BASE_URL, savedJobId) { update ->
                    progress = maxOf(progress, update.optInt("progress", 0))
                    status = update.optString("message", "আগের ভিডিও তৈরির কাজ চলছে।")
                }
                when (info.optString("status")) {
                    "completed" -> {
                        // The job may have completed while Android was backgrounded or the
                        // Activity was recreated. Cache its report immediately on recovery too.
                        runCatching {
                            val cachedReport = withContext(Dispatchers.IO) { getVideoReport(BuildConfig.API_BASE_URL, savedJobId) }
                            videoJobPreferences.edit().putString("report_" + savedJobId, cachedReport.toString()).apply()
                        }
                        val shareAllowed = info.optBoolean("share_allowed", false)
                        downloadPath = if (shareAllowed) info.optString("download_url", "") else ""
                        val autoDownloadQueued = shareAllowed && queueVideoDownloadIfNeeded(context, BuildConfig.API_BASE_URL, savedJobId, downloadPath)
                        status = if (shareAllowed) {
                            "ভিডিও তৈরি হয়েছে এবং সব নিরাপত্তা যাচাই পাস করেছে। চাইলে ভিডিও পরীক্ষা ও প্রতিবেদন শুনুন, অথবা ডাউনলোড করুন।"
                        } else {
                            "ভিডিও তৈরি হয়েছে, কিন্তু নিরাপত্তা যাচাই সম্পূর্ণ সফল হয়নি। তাই শেয়ার ও ডাউনলোড বন্ধ রাখা হয়েছে। কারণ জানতে ভিডিও পরীক্ষা ও প্রতিবেদন শুনুন।"
                        }
                    }
                    "failed" -> status = "ভিডিও তৈরি করা যায়নি: " + info.optString("message", "অজানা সমস্যা")
                }
                videoJobPreferences.edit().remove("active_job_id").apply()
            } catch (error: Exception) {
                status = "আগের ভিডিওর অগ্রগতি এখন পাওয়া যাচ্ছে না। ইন্টারনেট ঠিক হলে অ্যাপ আবার খুলে চেষ্টা করুন।"
            } finally {
                running = false
                runCatching { context.stopService(Intent(context, VideoWorkService::class.java)) }
            }
        }
    }

    LaunchedEffect(mode, hasSavedVoiceProfile) {
        val profile = File(context.filesDir, "voice_profile_sample")
        if (mode == "clone" && hasSavedVoiceProfile && profile.exists()) {
            audioUri = Uri.fromFile(profile)
            audioName = "ফোনে সংরক্ষিত নিজের কণ্ঠের নমুনা"
        } else if (mode != "clone" && audioUri?.scheme == "file" && audioUri?.path == profile.absolutePath) {
            audioUri = null
            audioName = ""
        }
    }

    val startVoiceRecording: () -> Unit = {
        // Give TalkBack time to finish speaking the button label before the microphone opens.
        scope.launch {
            status = "রেকর্ডিং শুরু হচ্ছে। টকব্যাকের কথা শেষ হওয়া পর্যন্ত একটু অপেক্ষা করুন।"
            delay(3000)
            var pendingRecorder: PcmVoiceRecorder? = null
            try {
                // Stop only this app's own TTS; never change accessibility audio.
                speechOutput?.stop()
                delay(300)
                val target = File(context.cacheDir, "voice_recording_preview.wav")
                target.delete()
                val candidate = PcmVoiceRecorder(target)
                pendingRecorder = candidate
                candidate.prepare()
                ContextCompat.startForegroundService(
                    context,
                    Intent(context, VideoWorkService::class.java).setAction(VideoWorkService.ACTION_START_RECORDING)
                )
                candidate.start()
                recorder = candidate
                pendingRecorder = null
                recordingFile = target
                isRecording = true
                recordingStartedAt = System.currentTimeMillis()
                recordingSecondsRemaining = 120
                autoStopTriggered = false
                status = "রেকর্ডিং শুরু হয়েছে। ফোনে সমর্থিত নয়েজ কমানো, ইকো কমানো ও ভলিউম সমান করার সুবিধা থাকলে অ্যাপ সেগুলো চালু করেছে। সর্বোচ্চ ২ মিনিট পর নিজে থেকেই বন্ধ হবে।"
            } catch (e: Exception) {
                pendingRecorder?.release()
                recorder = null
                isRecording = false
                runCatching { context.stopService(Intent(context, VideoWorkService::class.java)) }
                status = "রেকর্ডিং শুরু করা যায়নি। মাইক্রোফোনের অনুমতি ও ফোনের স্টোরেজ পরীক্ষা করুন।"
            }
        }
    }
    val recordPermissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) startVoiceRecording()
        else status = "নিজের কণ্ঠ রেকর্ড করতে মাইক্রোফোনের অনুমতি দিতে হবে।"
    }
    fun stopVoiceRecording() {
        val currentRecorder = recorder
        val target = recordingFile
        var captureResult: PcmVoiceRecorder.Result? = null
        var saved = false
        var tooShort = false
        try {
            captureResult = currentRecorder?.stop()
            saved = target != null && target.exists() && target.length() > 1000L &&
                captureResult != null && captureResult.durationMs >= 10_000L
            tooShort = !saved && captureResult != null
        } catch (_: Exception) {
            status = "রেকর্ডিং খুব ছোট হয়েছে বা সংরক্ষণ করা যায়নি। আবার ২০ থেকে ৩০ সেকেন্ড রেকর্ড করুন।"
        } finally {
            currentRecorder?.release()
            recorder = null
            recordingFile = null
            isRecording = false
            recordingStartedAt = 0L
            recordingSecondsRemaining = 120
            runCatching { context.stopService(Intent(context, VideoWorkService::class.java)) }
        }
        if (saved && target != null) {
            previewFile = target
            runCatching { previewPlayer?.release() }
            previewPlayer = null
            previewPlaying = false

            // Keep the recording as a temporary preview until the user explicitly saves it.
            val profile = File(context.filesDir, "voice_profile_sample")
            val tone = ToneGenerator(AudioManager.STREAM_MUSIC, 80)
            tone.startTone(ToneGenerator.TONE_PROP_ACK, 250)
            scope.launch { delay(350); tone.release() }
            val completion = if (profile.exists()) {
                "আগের সংরক্ষিত কণ্ঠ অক্ষত আছে। নতুন রেকর্ডিংটি শুনে ভালো লাগলে নিচের বোতাম চাপুন।"
            } else {
                "এখনো ফোনে সংরক্ষণ করা হয়নি। আগে রেকর্ড করা কণ্ঠ শুনুন, তারপর ভালো লাগলে সংরক্ষণ বোতাম চাপুন।"
            }
            val result = captureResult
            val sourceText = if (result?.usedVoiceCommunication == true) {
                "ফোনের যোগাযোগ-অডিও উৎস ব্যবহার হয়েছে।"
            } else {
                "ফোনের সাধারণ মাইক্রোফোন উৎস ব্যবহার হয়েছে; TalkBack-এর শব্দ রেকর্ডে আসতে পারে।"
            }
            val effectsText = result?.enabledEffects?.takeIf { it.isNotEmpty() }?.joinToString("، ")?.let {
                "চালু হওয়া অডিও সুবিধা: $it।"
            } ?: "এই ফোনে আলাদা অডিও পরিষ্কার করার সুবিধা পাওয়া যায়নি; মূল রেকর্ডিং অক্ষত রাখা হয়েছে।"
            status = (if (autoStopTriggered) "দুই মিনিট পূর্ণ হওয়ায় রেকর্ডিং স্বয়ংক্রিয়ভাবে বন্ধ হয়েছে। " else "রেকর্ডিং সম্পন্ন হয়েছে। ") +
                completion + " এখন নিজের কণ্ঠ শুনে দেখুন। $sourceText $effectsText TalkBack-এর শব্দ পুরোপুরি বাদ পড়বে—এ নিশ্চয়তা সব ফোনে নেই।"
        } else {
            target?.delete()
            previewFile = null
            status = if (tooShort) {
                "রেকর্ডিং অন্তত ১০ সেকেন্ড হতে হবে। ভালো ফলের জন্য ২০ থেকে ৩০ সেকেন্ড স্বাভাবিক স্বরে কথা বলুন।"
            } else {
                "রেকর্ডিং পাওয়া যায়নি বা সংরক্ষণ করা যায়নি। আবার ২০ থেকে ৩০ সেকেন্ড কথা বলে রেকর্ড করুন।"
            }
        }
    }

    LaunchedEffect(recordingStartedAt) {
        val startedAt = recordingStartedAt
        if (startedAt > 0L) {
            while (isRecording && recordingStartedAt == startedAt) {
                val elapsed = (System.currentTimeMillis() - startedAt).coerceAtLeast(0L)
                val remaining = (120 - (elapsed / 1000L).toInt()).coerceAtLeast(0)
                recordingSecondsRemaining = remaining
                if (remaining == 0) {
                    autoStopTriggered = true
                    stopVoiceRecording()
                    break
                }
                delay(250L)
            }
        }
    }

    val audioPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) {
            if (mode == "clone") {
                try {
                    val metadata = MediaMetadataRetriever()
                    val durationMs = try {
                        metadata.setDataSource(context, uri)
                        metadata.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: 0L
                    } finally {
                        metadata.release()
                    }
                    require(durationMs >= 10_000L) {
                        "অডিও নমুনা অন্তত ১০ সেকেন্ড হতে হবে। ভালো ফলের জন্য ২০ থেকে ৩০ সেকেন্ডের পরিষ্কার কণ্ঠ নির্বাচন করুন।"
                    }
                    val profile = File(context.filesDir, "voice_profile_sample")
                    val pendingProfile = File(context.filesDir, "voice_profile_sample.pending")
                    pendingProfile.delete()
                    try {
                        context.contentResolver.openInputStream(uri).use { input ->
                            requireNotNull(input) { "অডিও ফাইল খোলা যায়নি" }
                            pendingProfile.outputStream().use { output -> input.copyTo(output) }
                        }
                        require(pendingProfile.exists() && pendingProfile.length() > 1000L) {
                            "নির্বাচিত অডিও ফাইলটি খালি বা অসম্পূর্ণ। অন্য একটি অডিও নির্বাচন করুন।"
                        }
                        val backupProfile = File(context.filesDir, "voice_profile_sample.backup")
                        backupProfile.delete()
                        val hadPreviousProfile = profile.exists()
                        if (hadPreviousProfile && !profile.renameTo(backupProfile)) {
                            throw IllegalStateException("আগের কণ্ঠের নমুনা নিরাপদ রাখা যায়নি।")
                        }
                        if (!pendingProfile.renameTo(profile)) {
                            if (hadPreviousProfile) backupProfile.renameTo(profile)
                            throw IllegalStateException("নতুন কণ্ঠের নমুনা সংরক্ষণ করা যায়নি। আগের নমুনা অক্ষত রাখা হয়েছে।")
                        }
                        backupProfile.delete()
                    } finally {
                        pendingProfile.delete()
                    }
                    audioUri = Uri.fromFile(profile)
                    audioName = "ফোনে সংরক্ষিত নিজের কণ্ঠের নমুনা"
                    hasSavedVoiceProfile = true
                    status = "কণ্ঠের নমুনা শুধু এই ফোনের অ্যাপের ব্যক্তিগত স্টোরেজে সংরক্ষিত হয়েছে। ক্লোনিং চালালে সম্মতি দেওয়ার পর বাহ্যিক সার্ভারে পাঠানো হবে।"
                } catch (e: Exception) {
                    status = e.message ?: "কণ্ঠের নমুনা ফোনে সংরক্ষণ করা যায়নি।"
                }
            } else {
                audioUri = uri
                audioName = uri.lastPathSegment ?: "অডিও ফাইল নির্বাচন করা হয়েছে"
                mode = "audio"
                status = "অডিও ফাইল নির্বাচন করা হয়েছে।"
            }
        }
    }

    BackHandler(enabled = showSettings) { showSettings = false }
    BackHandler(enabled = isRecording && !showSettings) { stopVoiceRecording() }

    if (showSettings) {
        SettingsScreen(
            sceneInterval = sceneInterval,
            captionOffset = captionOffset,
            announceProgress = announceProgress,
            onAnnounceProgressChange = { enabled ->
                announceProgress = enabled
                context.getSharedPreferences("video_settings", Context.MODE_PRIVATE).edit().putBoolean("announce_progress", enabled).apply()
            },
            onCaptionOffsetChange = { seconds ->
                captionOffset = seconds
                context.getSharedPreferences("video_settings", Context.MODE_PRIVATE).edit().putFloat("caption_offset", seconds).apply()
            },
            mode = mode,
            onModeChange = { selectedMode ->
                mode = selectedMode
                showSettings = false
                status = when (selectedMode) {
                    "auto" -> "স্বয়ংক্রিয় ভয়েস নির্বাচিত হয়েছে। মূল স্ক্রিনে লেখা দিন।"
                    "audio" -> "অডিও ভয়েস নির্বাচিত হয়েছে। মূল স্ক্রিনে অডিও ফাইল বেছে নিন।"
                    else -> "নিজের ভয়েস নির্বাচিত হয়েছে। মূল স্ক্রিনে কণ্ঠের ইনপুট দিন।"
                }
            },
            onSceneIntervalChange = { seconds ->
                sceneInterval = seconds
                context.getSharedPreferences("video_settings", Context.MODE_PRIVATE).edit().putInt("scene_interval", seconds).apply()
            },
            hasSavedVoiceProfile = hasSavedVoiceProfile,
            voiceMode = selectedVoiceMode,
            voice1 = selectedVoice1,
            voice2 = selectedVoice2,
            onVoiceModeChange = { value ->
                selectedVoiceMode = value
                voicePreferences.edit().putString("voice_mode", value).apply()
            },
            onVoice1Change = { value ->
                selectedVoice1 = value
                voicePreferences.edit().putString("voice_1_voice", value).apply()
            },
            onVoice2Change = { value ->
                selectedVoice2 = value
                voicePreferences.edit().putString("voice_2_voice", value).apply()
            },
            onDeleteSavedFiles = {
                val deleted = File(context.filesDir, "voice_profile_sample").delete()
                context.cacheDir.listFiles()?.forEach { it.deleteRecursively() }
                hasSavedVoiceProfile = false
                if (audioUri?.scheme == "file") { audioUri = null; audioName = "" }
                status = if (deleted) "ফোনে সংরক্ষিত কণ্ঠের নমুনা ও অস্থায়ী অ্যাপ ফাইল মুছে ফেলা হয়েছে। Downloads ফোল্ডারের ভিডিও মুছতে ফোনের ফাইল ব্যবস্থাপক ব্যবহার করুন।"
                    else "অস্থায়ী অ্যাপ ফাইল মুছে ফেলা হয়েছে। সংরক্ষিত কণ্ঠের নমুনা পাওয়া যায়নি। Downloads ফোল্ডারের ভিডিও অক্ষত আছে।"
            },
            onBack = { showSettings = false }
        )
    } else {
    Column(
        modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("বাংলা এআই ভিডিও মেকার", modifier = Modifier.weight(1f), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            IconButton(onClick = { showSettings = true }, enabled = !running && !isRecording, modifier = Modifier.semantics { contentDescription = "সেটিংস খুলুন" }) {
                Icon(Icons.Filled.Settings, contentDescription = "সেটিংস")
            }
        }

        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                Text("এআই-এর সঙ্গে কথা বলুন", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
                Text("লিখে অথবা মাইক্রোফোনে বাংলায় ও ইংরেজিতে প্রশ্ন করুন। উত্তর লেখা ও কণ্ঠে শোনানো হবে। শেষ ৪০টি বার্তা এই ফোনে থাকবে; নতুন উত্তরে শেষ ১০টি বার্তা Cloudflare AI-কে প্রসঙ্গ হিসেবে পাঠানো হবে।")
                if (chatMessages.isNotEmpty()) {
                    Column(Modifier.fillMaxWidth().heightIn(max = 180.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        chatMessages.takeLast(10).forEach { line ->
                            Text(line, modifier = Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Polite })
                        }
                    }
                }
                OutlinedTextField(
                    value = chatInput,
                    onValueChange = { chatInput = it },
                    modifier = Modifier.fillMaxWidth(),
                    label = { Text("আপনার কথা বা প্রশ্ন") },
                    placeholder = { Text("এখানে লিখুন অথবা মাইক্রোফোন চাপুন") },
                    enabled = !chatBusy,
                    minLines = 2,
                    maxLines = 4
                )
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(
                        onClick = {
                            if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                                val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                                    putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                                    putExtra(RecognizerIntent.EXTRA_LANGUAGE, "bn-BD")
                                    putExtra(RecognizerIntent.EXTRA_PROMPT, "আপনার কথা বলুন")
                                }
                                runCatching { speechInputLauncher.launch(intent) }
                                    .onFailure { status = "এই ফোনে Speech Recognition চালু করা যায়নি।" }
                            } else speechPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                        },
                        modifier = Modifier.weight(1f),
                        enabled = !chatBusy
                    ) { Text("কথা বলুন") }
                    Button(onClick = { sendChat() }, modifier = Modifier.weight(1f), enabled = !chatBusy && chatInput.isNotBlank()) {
                        Text(if (chatBusy) "উত্তর আসছে" else "পাঠান")
                    }
                }
                if (chatMessages.isNotEmpty()) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        TextButton(onClick = { speechOutput?.stop() }, modifier = Modifier.weight(1f)) {
                            Text("উত্তর পড়া বন্ধ করুন")
                        }
                        TextButton(onClick = { clearChatMemory() }, modifier = Modifier.weight(1f)) {
                            Text("কথোপকথনের স্মৃতি মুছুন")
                        }
                    }
                }
            }
        }

        OutlinedButton(
            onClick = { showSettings = true },
            modifier = Modifier.fillMaxWidth(),
            enabled = !running && !isRecording
        ) {
            Text("ভিডিও পদ্ধতি: " + when (mode) {
                "audio" -> "অডিও ভয়েস"
                "clone" -> "নিজের ভয়েস"
                else -> "স্বয়ংক্রিয় ভয়েস"
            } + " — পরিবর্তন করতে চাপুন")
        }
        if (mode == "clone") {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("গুরুত্বপূর্ণ গোপনীয়তা সতর্কতা", fontWeight = FontWeight.Bold)
                    Text("আপনার কণ্ঠের নমুনা ফোনের ব্যক্তিগত অ্যাপ স্টোরেজে রাখা হয়। এই ফ্রি ডেমোতে আলাদা ক্লোন মডেল স্থায়ীভাবে সংরক্ষণের ব্যবস্থা নেই, তাই প্রতিটি ভিডিও তৈরির সময় অ্যাপ নমুনাটি স্বয়ংক্রিয়ভাবে Hugging Face-এর বাইরের ডেমো সার্ভারে পাঠাবে। সেই সার্ভারের সংরক্ষণ বা লগিং সম্পর্কে আমরা নিশ্চয়তা দিতে পারি না। ব্যক্তিগত বা গোপন কথা রেকর্ড করবেন না। এই সুবিধা পরীক্ষামূলক，একবারে সর্বোচ্চ ৩০০০ অক্ষর এবং ফলাফল নিশ্চিত নয়।")
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(checked = cloneConsent, onCheckedChange = { cloneConsent = it }, enabled = !running)
                        Text("আমি বুঝেছি এবং আমার নিজের কণ্ঠের নমুনা বাহ্যিক সার্ভারে পাঠাতে সম্মতি দিচ্ছি।")
                    }
                }
            }
        }
        OutlinedTextField(
            value = topic, onValueChange = { topic = it },
            modifier = Modifier.fillMaxWidth(),
            label = { Text("ভিডিওর বিষয়") },
            placeholder = { Text("যেমন: প্রতিবন্ধীদের কর্মসংস্থান") },
            singleLine = true, enabled = !running && !isRecording,
        )
        OutlinedButton(
            onClick = {
                if (topic.isBlank()) status = "আগে ভিডিওর বিষয় লিখুন।"
                else {
                    script = makeTopicDraft(topic.trim())
                    mode = "auto"
                    status = "বিষয় থেকে প্রাথমিক খসড়া তৈরি হয়েছে। ভিডিও করার আগে পড়ে সম্পাদনা করুন। এটি বিনামূল্যের টেমপ্লেট, সম্পূর্ণ AI-লেখা নয়।"
                }
            },
            modifier = Modifier.fillMaxWidth(), enabled = !running && !isRecording
        ) { Text("বিষয় থেকে খসড়া তৈরি করুন") }
        OutlinedTextField(
            value = script, onValueChange = { script = it },
            modifier = Modifier.fillMaxWidth().height(210.dp),
            label = { Text(if (mode == "clone") "নিজের কণ্ঠে পড়ার লেখা (সর্বোচ্চ ৩০০০ অক্ষর)" else if (mode == "audio") "বাংলা বা ইংরেজি লেখা (ঐচ্ছিক)" else "বাংলা বা ইংরেজি লেখা") },
            placeholder = { Text(if (mode == "audio") "লেখা থাকলে এখানে দিন। ফাঁকা রাখলে অডিওর কথা থেকে লেখা তৈরি হবে।" else "এখানে সম্পূর্ণ স্ক্রিপ্ট পেস্ট করুন") },
            minLines = 5, enabled = !running && !isRecording,
        )
        if (mode == "audio") {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("অডিও ভয়েস ইনপুট", fontWeight = FontWeight.SemiBold)
                    Text(if (audioName.isBlank()) "ভিডিওর জন্য ফোন থেকে একটি অডিও ফাইল বেছে নিন।" else "নির্বাচিত অডিও: $audioName")
                    Text("লেখা না দিলেও হবে। অডিওর বাংলা বা ইংরেজি কথা AI শুনে লিখে নেবে এবং সেই অর্থ অনুযায়ী ছবি পরিকল্পনা করবে।")
                    OutlinedButton(onClick = { audioPicker.launch("audio/*") }, modifier = Modifier.fillMaxWidth(), enabled = !running) {
                        Text(if (audioName.isBlank()) "অডিও ফাইল নির্বাচন করুন" else "অন্য অডিও নির্বাচন করুন")
                    }
                }
            }
        }
        if (mode == "clone") {
            OutlinedButton(
                onClick = {
                    if (isRecording) stopVoiceRecording()
                    else if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) startVoiceRecording()
                    else recordPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
                },
                modifier = Modifier.fillMaxWidth(),
                enabled = !running
            ) {
                Text(if (isRecording) "রেকর্ডিং বন্ধ করুন" else "নিজের কণ্ঠ রেকর্ড করুন")
            }
            if (isRecording) {
                Text(
                    "রেকর্ডিং চলছে। সময় বাকি: " + String.format(Locale.US, "%02d:%02d", recordingSecondsRemaining / 60, recordingSecondsRemaining % 60),
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold
                )
            }
            if (previewFile == null && !isRecording) {
                Text(
                    "রেকর্ড বোতাম চাপার পর টকব্যাকের কথা শেষ হওয়া পর্যন্ত ৩ সেকেন্ড অপেক্ষা করুন, তারপর কথা বলা শুরু করুন। রেকর্ডিং চলাকালে স্ক্রিনে অপ্রয়োজনীয় টাচ করবেন না। বন্ধ করার বোতাম চাপলে রেকর্ড সঙ্গে সঙ্গে বন্ধ হবে। শান্ত ঘরে ২০ থেকে ১২০ সেকেন্ড স্বাভাবিক স্বরে কথা বলুন। সর্বোচ্চ ২ মিনিট হলে অ্যাপ নিজে থেকে রেকর্ড বন্ধ করবে। ফোন মুখ থেকে প্রায় এক হাত দূরে রাখুন। ফ্যান, গান বা অন্য মানুষের কথা যেন পেছনে না থাকে।",
                    style = MaterialTheme.typography.bodyMedium
                )
            }
            if (previewFile != null && !isRecording) {
                OutlinedButton(onClick = {
                    try {
                        runCatching { previewPlayer?.release() }
                        val player = MediaPlayer().apply {
                            setDataSource(previewFile!!.absolutePath)
                            setOnCompletionListener { it.release(); previewPlayer = null; previewPlaying = false; status = "কণ্ঠ শোনা শেষ হয়েছে। ভালো লাগলে সংরক্ষণ করুন।" }
                            prepare()
                            start()
                        }
                        previewPlayer = player
                        previewPlaying = true
                        status = "আপনার রেকর্ড করা কণ্ঠ বাজছে।"
                    } catch (e: Exception) { previewPlaying = false; status = "রেকর্ড করা কণ্ঠ বাজানো যাচ্ছে না। আবার রেকর্ড করুন।" }
                }, modifier = Modifier.fillMaxWidth(), enabled = !previewPlaying) { Text("রেকর্ড করা নিজের কণ্ঠ শুনুন") }
                OutlinedButton(onClick = { runCatching { previewPlayer?.stop() }; runCatching { previewPlayer?.release() }; previewPlayer = null; previewPlaying = false; status = "কণ্ঠ শোনা বন্ধ হয়েছে।" }, modifier = Modifier.fillMaxWidth(), enabled = previewPlaying) { Text("কণ্ঠ শোনা বন্ধ করুন") }
                Button(onClick = {
                    try {
                        val source = previewFile ?: error("রেকর্ডিং পাওয়া যায়নি")
                        val profile = File(context.filesDir, "voice_profile_sample")
                        val pendingProfile = File(context.filesDir, "voice_profile_sample.pending")
                        val backupProfile = File(context.filesDir, "voice_profile_sample.backup")
                        pendingProfile.delete()
                        backupProfile.delete()
                        try {
                            source.inputStream().use { input ->
                                pendingProfile.outputStream().use { output -> input.copyTo(output) }
                            }
                            require(pendingProfile.exists() && pendingProfile.length() > 1000L) {
                                "রেকর্ড করা অডিও খালি বা অসম্পূর্ণ। আবার রেকর্ড করুন।"
                            }
                            val hadPreviousProfile = profile.exists()
                            if (hadPreviousProfile && !profile.renameTo(backupProfile)) {
                                error("আগের কণ্ঠের নমুনা নিরাপদ রাখা যায়নি।")
                            }
                            if (!pendingProfile.renameTo(profile)) {
                                if (hadPreviousProfile) backupProfile.renameTo(profile)
                                error("নতুন কণ্ঠের নমুনা সংরক্ষণ করা যায়নি। আগের নমুনা অক্ষত রাখা হয়েছে।")
                            }
                            backupProfile.delete()
                        } finally {
                            pendingProfile.delete()
                        }
                        audioUri = Uri.fromFile(profile)
                        audioName = "ফোনে সংরক্ষিত নিজের কণ্ঠের নমুনা"
                        hasSavedVoiceProfile = true
                        mode = "clone"
                        source.delete()
                        previewFile = null
                        status = "আপনার কণ্ঠ ফোনে সংরক্ষণ করা হয়েছে। এখন নিজের কণ্ঠের পদ্ধতি বেছে ভিডিও তৈরি করতে পারবেন।"
                    } catch (e: Exception) { status = "কণ্ঠ সংরক্ষণ করা যায়নি। আবার চেষ্টা করুন।" }
                }, modifier = Modifier.fillMaxWidth(), enabled = !running && !previewPlaying) { Text(if (hasSavedVoiceProfile) "এই রেকর্ডিং দিয়ে সংরক্ষিত কণ্ঠ বদলান" else "নিজের কণ্ঠ সংরক্ষণ করুন") }
                OutlinedButton(onClick = { runCatching { previewPlayer?.stop() }; runCatching { previewPlayer?.release() }; previewPlayer = null; previewPlaying = false; previewFile?.delete(); previewFile = null; status = "রেকর্ড করা কণ্ঠ বাতিল করা হয়েছে। চাইলে আবার রেকর্ড করুন।" }, modifier = Modifier.fillMaxWidth()) { Text("রেকর্ডিং বাতিল করুন") }
            }
            OutlinedButton(onClick = { audioPicker.launch("audio/*") }, modifier = Modifier.fillMaxWidth(), enabled = !running && !isRecording) {
                Text(if (hasSavedVoiceProfile) "সংরক্ষিত কণ্ঠ বদলান" else "নিজের কণ্ঠের নমুনা নির্বাচন করুন")
            }
            if (hasSavedVoiceProfile) {
                Text(
                    "সংরক্ষিত কণ্ঠ: এই ফোনে পাওয়া গেছে। নিচের বোতাম চাপলে রেকর্ডটি শুনে নিশ্চিত হতে পারবেন।",
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite }
                )
                OutlinedButton(
                    onClick = {
                        try {
                            val profile = File(context.filesDir, "voice_profile_sample")
                            require(profile.exists() && profile.length() > 1000L) { "সংরক্ষিত কণ্ঠের ফাইল পাওয়া যায়নি। আবার রেকর্ড করুন।" }
                            runCatching { previewPlayer?.release() }
                            val player = MediaPlayer().apply {
                                setDataSource(profile.absolutePath)
                                setOnCompletionListener {
                                    it.release()
                                    previewPlayer = null
                                    previewPlaying = false
                                    status = "সংরক্ষিত কণ্ঠ শোনা শেষ হয়েছে।"
                                }
                                prepare()
                                start()
                            }
                            previewPlayer = player
                            previewPlaying = true
                            status = "ফোনে সংরক্ষিত আপনার নিজের কণ্ঠ বাজছে।"
                        } catch (e: Exception) {
                            previewPlaying = false
                            status = e.message ?: "সংরক্ষিত কণ্ঠ শোনা যাচ্ছে না।"
                        }
                    },
                    modifier = Modifier.fillMaxWidth(),
                    enabled = !previewPlaying && !running
                ) { Text("সংরক্ষিত কণ্ঠ শুনুন") }
                OutlinedButton(
                    onClick = {
                        runCatching { previewPlayer?.stop() }
                        runCatching { previewPlayer?.release() }
                        previewPlayer = null
                        previewPlaying = false
                        status = "সংরক্ষিত কণ্ঠ শোনা বন্ধ হয়েছে।"
                    },
                    modifier = Modifier.fillMaxWidth(),
                    enabled = previewPlaying
                ) { Text("কণ্ঠ শোনা বন্ধ করুন") }
                Text("নমুনাটি অ্যাপের ব্যক্তিগত স্টোরেজে থাকে; সাধারণ ফাইল ম্যানেজারে দেখা যায় না।", style = MaterialTheme.typography.bodySmall)
            }
        }
        Button(
            onClick = {
                online = isInternetAvailable(context)
                val baseUrl = BuildConfig.API_BASE_URL.trim().trimEnd('/')
                when {
                    script.isBlank() && !(mode == "audio" && audioUri != null) -> status = "বাংলা বা ইংরেজি লেখা দিন, অথবা অডিও মোডে একটি অডিও ফাইল নির্বাচন করুন।"
                    mode == "clone" && script.trim().length > 3000 -> status = "নিজের কণ্ঠে একবারে সর্বোচ্চ ৩০০০ অক্ষর দিন।"
                    mode == "clone" && !cloneConsent -> status = "আগে বাহ্যিক সার্ভারে কণ্ঠ পাঠানোর সতর্কতা পড়ে সম্মতি দিন।"
                    !online -> status = "ভিডিও তৈরি করতে ইন্টারনেট সংযোগ দিন।"
                    baseUrl.isBlank() -> status = "অনলাইন API ঠিকানা এখনো সেট করা হয়নি। সার্ভার স্থাপন ও API ঠিকানা যুক্ত করার পর ভিডিও তৈরি চালু হবে।"
                    mode in listOf("audio", "clone") && audioUri == null -> status = "অডিও ফাইল নির্বাচন করুন।"
                    else -> {
                        ContextCompat.startForegroundService(
                            context,
                            Intent(context, VideoWorkService::class.java).setAction(VideoWorkService.ACTION_START)
                        )
                        running = true
                        progress = 0
                        downloadPath = ""
                        currentJobId = ""
                        reportText = ""
                        status = "অনলাইন সার্ভারে কাজ পাঠানো হচ্ছে।"
                        scope.launch {
                            var jobFinished = false
                            try {
                                val job = withContext(Dispatchers.IO) { createJob(context, baseUrl, script.trim(), mode, audioUri, cloneConsent, captionOffset, sceneInterval, selectedVoiceMode, selectedVoice1, selectedVoice2) }
                                val jobId = job.getString("id")
                                videoJobPreferences.edit().putString("active_job_id", jobId).apply()
                                status = "অনুরোধ গ্রহণ করা হয়েছে। ভিডিও তৈরি চলছে।"
                                val info = awaitVideoJob(baseUrl, jobId) { update ->
                                    progress = maxOf(progress, update.optInt("progress", 0))
                                    status = update.optString("message", "ভিডিও তৈরি চলছে।")
                                }
                                jobFinished = true
                                when (info.optString("status")) {
                                    "completed" -> {
                                        currentJobId = jobId
                                        // Cache the technical report on-device immediately while the
                                        // Render instance and its temporary video file are still available.
                                        runCatching {
                                            val cachedReport = withContext(Dispatchers.IO) { getVideoReport(baseUrl, jobId) }
                                            videoJobPreferences.edit().putString("report_" + jobId, cachedReport.toString()).apply()
                                        }
                                        val shareAllowed = info.optBoolean("share_allowed", false)
                                        downloadPath = if (shareAllowed) info.optString("download_url", "") else ""
                                        val autoDownloadQueued = shareAllowed && queueVideoDownloadIfNeeded(context, baseUrl, jobId, downloadPath)
                                        status = if (shareAllowed) {
                                            "ভিডিও তৈরি হয়েছে এবং সব নিরাপত্তা যাচাই পাস করেছে। চাইলে ভিডিও পরীক্ষা ও প্রতিবেদন শুনুন, অথবা ডাউনলোড করুন।"
                                        } else {
                                            "ভিডিও তৈরি হয়েছে, কিন্তু নিরাপত্তা যাচাই সম্পূর্ণ সফল হয়নি। তাই শেয়ার ও ডাউনলোড বন্ধ রাখা হয়েছে। কারণ জানতে ভিডিও পরীক্ষা ও প্রতিবেদন শুনুন।"
                                        }
                                    }
                                    "failed" -> status = "ভিডিও তৈরি করা যায়নি: " + info.optString("message", "অজানা সমস্যা")
                                }
                            } catch (e: Exception) {
                                status = "সংযোগ বা ভিডিও তৈরিতে সমস্যা হয়েছে: " + (e.message ?: "অজানা সমস্যা")
                            } finally {
                                if (jobFinished) videoJobPreferences.edit().remove("active_job_id").apply()
                                cloneConsent = false
                                running = false
                                runCatching {
                                    context.stopService(Intent(context, VideoWorkService::class.java))
                                }
                            }
                        }
                    }
                }
            },
            modifier = Modifier.fillMaxWidth(), enabled = !running && !isRecording
        ) { Text(if (running) "ভিডিও তৈরি হচ্ছে" else "ভিডিও তৈরি করুন") }

        if (running) {
            Row(
                modifier = Modifier.semantics {
                    if (announceProgress) liveRegion = LiveRegionMode.Polite
                    contentDescription = "ভিডিও তৈরির অগ্রগতি $progress শতাংশ"
                },
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                CircularProgressIndicator()
                Text("অগ্রগতি: " + progress + " শতাংশ")
            }
        }
        if (downloadPath.isNotBlank()) {
            Button(
                onClick = {
                    val baseUrl = BuildConfig.API_BASE_URL.trim().trimEnd('/')
                    val request = DownloadManager.Request(Uri.parse(baseUrl + downloadPath))
                        .setTitle("Bangla AI ভিডিও")
                        .setDescription("তৈরি হওয়া ভিডিও ডাউনলোড হচ্ছে")
                        .setMimeType("video/mp4")
                        .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                        .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, "BanglaAI-" + UUID.randomUUID() + ".mp4")
                    val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
                    manager.enqueue(request)
                    status = "ভিডিও ডাউনলোড শুরু হয়েছে। ডাউনলোড শেষ হলে ফোনের Downloads ফোল্ডারে পাবে।"
                },
                modifier = Modifier.fillMaxWidth()
            ) { Text("ভিডিও ডাউনলোড করুন") }
        }
        if (downloadPath.isNotBlank() && currentJobId.isNotBlank()) {
            Button(
                onClick = {
                    scope.launch {
                        status = "ভিডিও শেয়ারের জন্য প্রস্তুত করা হচ্ছে। ডাউনলোড সম্পন্ন হওয়া পর্যন্ত অপেক্ষা করুন।"
                        val baseUrl = BuildConfig.API_BASE_URL.trim().trimEnd('/')
                        val queued = queueVideoDownloadIfNeeded(context, baseUrl, currentJobId, downloadPath)
                        val preferences = context.getSharedPreferences("video_download_queue", Context.MODE_PRIVATE)
                        val downloadId = preferences.getLong(currentJobId, -1L)
                        if (!queued || downloadId < 0L) {
                            status = "ভিডিও ডাউনলোড শুরু করা যায়নি। পরে আবার চেষ্টা করুন।"
                        } else {
                            val uri = awaitDownloadedVideoUri(context, downloadId)
                            if (uri == null) {
                                status = "ভিডিও ডাউনলোড সম্পন্ন হয়নি। ইন্টারনেট ও Downloads ফোল্ডার পরীক্ষা করে আবার চেষ্টা করুন।"
                            } else {
                                try {
                                    val sendIntent = Intent(Intent.ACTION_SEND).apply {
                                        type = "video/mp4"
                                        putExtra(Intent.EXTRA_STREAM, uri)
                                        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                    }
                                    context.startActivity(Intent.createChooser(sendIntent, "ভিডিও শেয়ার করুন"))
                                    status = "ভিডিও শেয়ার করার অ্যাপ নির্বাচন করুন।"
                                } catch (_: Exception) {
                                    status = "ফোনে ভিডিও শেয়ার করার উপযুক্ত অ্যাপ পাওয়া যায়নি। Downloads থেকে ভিডিওটি শেয়ার করুন।"
                                }
                            }
                        }
                    }
                },
                modifier = Modifier.fillMaxWidth()
            ) { Text("অন্যান্য অ্যাপে ভিডিও শেয়ার করুন") }
        }
        if (currentJobId.isNotBlank()) {
            Button(
                onClick = {
                    val baseUrl = BuildConfig.API_BASE_URL.trim().trimEnd('/')
                    reportRunning = true
                    reportText = ""
                    status = "ভিডিওর প্রযুক্তিগত পরীক্ষা চলছে।"
                    scope.launch {
                        try {
                            val cachedJson = videoJobPreferences.getString("report_" + currentJobId, null)
                            val report = if (!cachedJson.isNullOrBlank()) {
                                JSONObject(cachedJson)
                            } else {
                                withContext(Dispatchers.IO) { getVideoReport(baseUrl, currentJobId) }.also {
                                    videoJobPreferences.edit().putString("report_" + currentJobId, it.toString()).apply()
                                }
                            }
                            reportText = buildString {
                                append(report.optString("report_text", "পরীক্ষার প্রতিবেদন পাওয়া যায়নি।"))
                                val scenes = report.optJSONArray("scene_audit")
                                if (scenes != null && scenes.length() > 0) {
                                    append("\n\nদৃশ্য অনুযায়ী বিস্তারিত প্রতিবেদন। মোট দৃশ্য: ")
                                    append(scenes.length())
                                    for (index in 0 until scenes.length()) {
                                        val scene = scenes.optJSONObject(index) ?: continue
                                        append("\n\nদৃশ্য ")
                                        append(scene.optInt("scene_number", index + 1))
                                        val narration = scene.optString("narration").trim()
                                        if (narration.isNotBlank()) {
                                            append("। বর্ণনা: ")
                                            append(narration)
                                        }
                                        val visual = scene.optString("visual_description").trim()
                                        if (visual.isNotBlank()) {
                                            append("। ছবির পরিকল্পনা: ")
                                            append(visual)
                                        }
                                        val source = when (scene.optString("image_source")) {
                                            "ai_generated" -> "কৃত্রিম বুদ্ধিমত্তায় তৈরি ছবি"
                                            "licensed_contextual" -> "লাইসেন্সযুক্ত প্রাসঙ্গিক ছবি"
                                            "licensed_contextual_after_rejected_ai" -> "বিকল্প লাইসেন্সযুক্ত ছবি"
                                            "topic_graphic" -> "বিষয়ভিত্তিক গ্রাফিক"
                                            else -> "উৎস অজানা"
                                        }
                                        append("। ছবির উৎস: ")
                                        append(source)
                                        val matchStatus = when (scene.optString("semantic_status")) {
                                            "matched" -> "ছবির সঙ্গে বিষয়ের মিল পাওয়া গেছে"
                                            "retry_matched" -> "নতুন ছবিতে বিষয়ের মিল পাওয়া গেছে"
                                            "mismatched" -> "ছবির সঙ্গে বিষয়ের অমিল পাওয়া গেছে"
                                            "retry_mismatched" -> "নতুন ছবিতেও বিষয়ের অমিল পাওয়া গেছে"
                                            "unavailable" -> "ছবির মিল যাচাই করা যায়নি"
                                            "retry_unavailable" -> "বিকল্প ছবির মিল যাচাই করা যায়নি"
                                            else -> "ছবির বিষয়বস্তু যাচাই করা হয়নি"
                                        }
                                        append("। প্রাথমিক ছবির যাচাই: ")
                                        append(matchStatus)
                                        val finalVisualStatus = when (scene.optString("final_visual_status")) {
                                            "matched" -> "চূড়ান্ত ছবির সঙ্গে বিষয়ের মিল পাওয়া গেছে"
                                            "retry_matched" -> "নতুন চূড়ান্ত ছবিতে পুনরায় যাচাইয়ে বিষয়ের মিল পাওয়া গেছে"
                                            "mismatched" -> "চূড়ান্ত ছবির সঙ্গে বর্ণনার বিষয়বস্তুর অমিল পাওয়া গেছে"
                                            "retry_mismatched" -> "নতুন ছবিতেও পুনরায় যাচাইয়ে বিষয়ের অমিল পাওয়া গেছে"
                                            "unavailable" -> "চূড়ান্ত ছবির বিষয়ের মিল যাচাইয়ের উত্তর পাওয়া যায়নি"
                                            "retry_unavailable" -> "নতুন চূড়ান্ত ছবির বিষয়ের মিল যাচাইয়ের উত্তর পাওয়া যায়নি"
                                            "topic_graphic_unavailable" -> "চূড়ান্ত বিষয়ভিত্তিক গ্রাফিকের যাচাইয়ের উত্তর পাওয়া যায়নি"
                                            "topic_graphic_mismatched" -> "চূড়ান্ত বিষয়ভিত্তিক গ্রাফিকের সঙ্গে বর্ণনার অমিল পাওয়া গেছে"
                                            "not_reviewed" -> "চূড়ান্ত ছবির অর্থগত যাচাই করা হয়নি"
                                            "topic_graphic_unreviewed" -> "চূড়ান্ত বিষয়ভিত্তিক গ্রাফিকের অর্থগত যাচাই করা হয়নি"
                                            else -> "চূড়ান্ত ছবির যাচাইয়ের অবস্থা অনির্দিষ্ট"
                                        }
                                        append("। চূড়ান্ত ছবির অবস্থা: ")
                                        append(finalVisualStatus)
                                        val finalDescription = scene.optString("final_visual_description")
                                        if (finalDescription.isNotBlank()) {
                                            append("। চূড়ান্ত ছবির বিবরণ: ")
                                            append(finalDescription)
                                        }
                                        if (scene.optBoolean("duplicate_detected")) {
                                            append("। আগের দৃশ্যের সঙ্গে একই রকম ছবি ধরা পড়েছিল")
                                            when (scene.optString("duplicate_retry_action")) {
                                                "accepted_distinct_photo" -> append("। বিকল্প আলাদা ছবি নেওয়া হয়েছে এবং বিষয়ের সঙ্গে মিল পাওয়া গেছে")
                                                "accepted_distinct_photo_unverified" -> append("। বিকল্প আলাদা ছবি নেওয়া হয়েছে, তবে বিষয়ের মিল যাচাই করা যায়নি")
                                                "accepted_distinct_photo_unreviewed" -> append("। বিকল্প আলাদা ছবি নেওয়া হয়েছে, তবে বিষয়ের মিল যাচাই করা হয়নি")
                                                "accepted_distinct_visual" -> append("। বিকল্প আলাদা দৃশ্য নেওয়া হয়েছে")
                                                "topic_graphic_after_duplicate_retry" -> append("। বিকল্প চেষ্টা করেও মিল থাকায় বিষয়ভিত্তিক গ্রাফিক নেওয়া হয়েছে")
                                                else -> append("। বিকল্প ছবি নেওয়ার চেষ্টা হয়েছে")
                                            }
                                        }
                                    }
                                }
                            }
                            status = "ভিডিও পরীক্ষা সম্পন্ন হয়েছে। নিচের সম্পূর্ণ প্রতিবেদন TalkBack দিয়ে পড়ুন।"
                        } catch (e: Exception) {
                            reportText = "ভিডিও পরীক্ষা করা যায়নি: " + (e.message ?: "অজানা সমস্যা")
                            status = reportText
                        } finally {
                            reportRunning = false
                        }
                    }
                },
                modifier = Modifier.fillMaxWidth(),
                enabled = !reportRunning && currentJobId.isNotBlank()
            ) { Text(if (reportRunning) "ভিডিও পরীক্ষা চলছে" else "ভিডিও পরীক্ষা ও প্রতিবেদন শুনুন") }
            if (reportText.isNotBlank()) {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(14.dp)) {
                        Text("ভিডিও পরীক্ষার প্রতিবেদন", fontWeight = FontWeight.SemiBold)
                        Spacer(Modifier.height(6.dp))
                        Text(reportText, modifier = Modifier.semantics { contentDescription = "ভিডিও পরীক্ষার প্রতিবেদন: " + reportText })
                    }
                }
            }
        }
        if (!running && !isRecording && downloadPath.isBlank() && status != "অনলাইন সার্ভার যুক্ত হলে এখানে ভিডিও তৈরির অবস্থা দেখা যাবে।") {
            Text(status, modifier = Modifier
                .fillMaxWidth()
                .semantics {
                    if (announceProgress) liveRegion = LiveRegionMode.Polite
                    contentDescription = "বর্তমান অবস্থা: " + status
                })
        }
    }
    }
}

@Composable
private fun VoiceChoiceRow(
    voiceId: String,
    label: String,
    selected: Boolean,
    onSelect: () -> Unit,
    onPlay: () -> Unit
) {
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Row(Modifier.weight(1f).selectable(selected = selected, role = Role.RadioButton, onClick = onSelect), verticalAlignment = Alignment.CenterVertically) {
            RadioButton(selected = selected, onClick = null)
            Text(label)
        }
        OutlinedButton(
            onClick = onPlay,
            modifier = Modifier.semantics {
                contentDescription = "$label কণ্ঠের নমুনা শুনুন"
            }
        ) {
            Text("শুনুন")
        }
    }
}

private suspend fun playVoicePreview(
    context: Context,
    baseUrl: String,
    voiceId: String,
    onStatus: (String) -> Unit
): MediaPlayer {
    require(voiceId.matches(Regex("[A-Za-z0-9-]{3,80}"))) { "ভয়েসের পরিচয় সঠিক নয়।" }
    require(baseUrl.startsWith("https://")) { "নিরাপদ ইন্টারনেট সংযোগ পাওয়া যায়নি।" }
    val encodedVoice = java.net.URLEncoder.encode(voiceId, "UTF-8")
    val previewUrl = "$baseUrl/api/voice-preview?voice=$encodedVoice"
    onStatus("ইন্টারনেট থেকে কণ্ঠের নমুনা সরাসরি চালু হচ্ছে; ফোনে অডিও ফাইল সংরক্ষণ করা হবে না।")
    val player = MediaPlayer()
    try {
        player.setAudioAttributes(
            AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                .build()
        )
        player.setDataSource(context, Uri.parse(previewUrl), mapOf("Accept" to "audio/mpeg"))
        player.setOnPreparedListener {
            it.start()
            onStatus("নমুনা বাজছে: $voiceId")
        }
        player.setOnCompletionListener {
            onStatus("নমুনা শোনা শেষ হয়েছে।")
            it.release()
        }
        player.setOnErrorListener { mediaPlayer, what, extra ->
            onStatus("অডিও চালাতে সমস্যা হয়েছে (কোড $what/$extra)। ইন্টারনেট সংযোগ পরীক্ষা করে আবার শুনুন।")
            mediaPlayer.release()
            true
        }
        player.prepareAsync()
        onStatus("অডিও প্রস্তুত হচ্ছে, একটু অপেক্ষা করুন।")
        return player
    } catch (error: Exception) {
        runCatching { player.release() }
        throw IllegalStateException("অডিও প্লেয়ার চালু হয়নি: " + (error.message ?: "অজানা ত্রুটি"), error)
    }
}

@Composable
private fun SettingsScreen(
    sceneInterval: Int,
    captionOffset: Float,
    announceProgress: Boolean,
    onAnnounceProgressChange: (Boolean) -> Unit,
    onCaptionOffsetChange: (Float) -> Unit,
    mode: String,
    onModeChange: (String) -> Unit,
    onSceneIntervalChange: (Int) -> Unit,
    hasSavedVoiceProfile: Boolean,
    voiceMode: String,
    voice1: String,
    voice2: String,
    onVoiceModeChange: (String) -> Unit,
    onVoice1Change: (String) -> Unit,
    onVoice2Change: (String) -> Unit,
    onDeleteSavedFiles: () -> Unit,
    onBack: () -> Unit
) {
    var expandedSection by remember { mutableStateOf("video") }
    var showDeleteConfirmation by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val accessibilityView = LocalView.current
    val previewScope = rememberCoroutineScope()

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text("সেটিংস", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
            TextButton(onClick = onBack) { Text("ফিরে যান") }
        }

        SettingsGroup(
            title = "ভিডিও ও ভয়েস",
            summary = "ভিডিও তৈরির পদ্ধতি নির্বাচন",
            expanded = expandedSection == "video",
            onToggle = { expandedSection = if (expandedSection == "video") "" else "video" }
        ) {
            listOf(
                "auto" to "স্বয়ংক্রিয় ভয়েস",
                "audio" to "নিজের অডিও",
                "clone" to "নিজের কণ্ঠ"
            ).forEach { (value, label) ->
                Row(
                    modifier = Modifier.fillMaxWidth()
                        .selectable(selected = mode == value, role = Role.RadioButton, onClick = { onModeChange(value) })
                        .padding(vertical = 7.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    RadioButton(selected = mode == value, onClick = null)
                    Spacer(Modifier.width(10.dp))
                    Text(label, style = MaterialTheme.typography.bodyLarge)
                }
            }
        }

        SettingsGroup(
            title = "স্বয়ংক্রিয় কণ্ঠ নির্বাচন",
            summary = "পুরুষ, নারী অথবা কথোপকথনের জন্য ডুয়েল কণ্ঠ বেছে নিন এবং নমুনা শুনুন",
            expanded = expandedSection == "voice_picker",
            onToggle = { expandedSection = if (expandedSection == "voice_picker") "" else "voice_picker" }
        ) {
            var previewStatus by remember { mutableStateOf("কণ্ঠের নমুনা শুনতে শুনুন বোতাম চাপুন।") }
            var activePreview by remember { mutableStateOf<MediaPlayer?>(null) }
            var previewLoading by remember { mutableStateOf(false) }
            DisposableEffect(Unit) {
                onDispose { runCatching { activePreview?.release() } }
            }
            fun startVoicePreview(id: String, label: String) {
                runCatching { activePreview?.release() }
                activePreview = null
                previewLoading = true
                previewStatus = "$label নমুনা লোড হচ্ছে।"
                accessibilityView.announceForAccessibility(previewStatus)
                previewScope.launch {
                    try {
                        activePreview = playVoicePreview(context, BuildConfig.API_BASE_URL.trim().trimEnd('/'), id) { message ->
                            previewStatus = message
                            accessibilityView.announceForAccessibility(message)
                        }
                    } catch (error: Exception) {
                        val message = error.message?.take(220) ?: "কণ্ঠের নমুনা চালানো যায়নি।"
                        previewStatus = message
                        accessibilityView.announceForAccessibility(message)
                    } finally {
                        previewLoading = false
                    }
                }
            }
            Text("ভিডিওর কণ্ঠের ধরন")
            Text("দুটি কণ্ঠ আলাদাভাবে বেছে নিন—একই ধরনের দুটি পুরুষ বা দুটি নারী কণ্ঠও নেওয়া যাবে। ডুয়েল চালু করলে AI কথার পালাবদল বুঝে কণ্ঠ বসাবে; একক বর্ণনায় প্রথম কণ্ঠ থাকবে।", style = MaterialTheme.typography.bodySmall)
            Text("কোনো নমুনা আগে থেকে ডাউনলোড হবে না। শুনুন চাপলে নির্বাচিত কণ্ঠ ইন্টারনেট থেকে সরাসরি বাজবে; ফোনে MP3 ফাইল জমা হবে না।", style = MaterialTheme.typography.bodySmall)
            listOf("auto" to "লেখার ধরন অনুযায়ী স্বয়ংক্রিয়", "single_male" to "শুধু পুরুষ কণ্ঠ", "single_female" to "শুধু নারী কণ্ঠ", "dual" to "ডুয়েল ভয়েস — নির্বাচিত দুটি কণ্ঠ").forEach { (value, label) ->
                Row(Modifier.fillMaxWidth().selectable(selected = voiceMode == value, role = Role.RadioButton, onClick = { onVoiceModeChange(value) }).padding(vertical = 5.dp), verticalAlignment = Alignment.CenterVertically) {
                    RadioButton(selected = voiceMode == value, onClick = null)
                    Text(label)
                }
            }
            HorizontalDivider()
            val voiceOptions = listOf(
                "bn-BD-PradeepNeural" to "বাংলা পুরুষ — বাংলাদেশ",
                "bn-IN-BashkarNeural" to "বাংলা পুরুষ — ভারত",
                "bn-BD-NabanitaNeural" to "বাংলা নারী — বাংলাদেশ",
                "bn-IN-TanishaaNeural" to "বাংলা নারী — ভারত"
            )
            Text("প্রথম কণ্ঠ — voice 1")
            voiceOptions.forEach { (id, label) ->
                VoiceChoiceRow(id, label, voice1 == id, onSelect = { onVoice1Change(id) }, onPlay = { startVoicePreview(id, label) })
            }
            HorizontalDivider()
            Text("দ্বিতীয় কণ্ঠ — voice 2")
            voiceOptions.forEach { (id, label) ->
                VoiceChoiceRow(id, label, voice2 == id, onSelect = { onVoice2Change(id) }, onPlay = { startVoicePreview(id, label) })
            }
            Text("ইংরেজি অংশে একই বক্তার কণ্ঠের উপযুক্ত Guy বা Jenny সংস্করণ স্বয়ংক্রিয়ভাবে ব্যবহৃত হবে।", style = MaterialTheme.typography.bodySmall)
            Text(previewStatus, modifier = Modifier.semantics { liveRegion = LiveRegionMode.Assertive })
            OutlinedButton(
                onClick = {
                    runCatching { activePreview?.stop() }
                    runCatching { activePreview?.release() }
                    activePreview = null
                    previewLoading = false
                    previewStatus = "নমুনা শোনা বন্ধ হয়েছে।"
                    accessibilityView.announceForAccessibility(previewStatus)
                },
                enabled = activePreview != null || previewLoading,
                modifier = Modifier.fillMaxWidth()
            ) { Text("নমুনা শোনা বন্ধ করুন") }
        }

        SettingsGroup(
            title = "ছবি ও সাবটাইটেল",
            summary = "দৃশ্য পরিবর্তন ও লেখার সময়",
            expanded = expandedSection == "visual",
            onToggle = { expandedSection = if (expandedSection == "visual") "" else "visual" }
        ) {
            Text("কত সেকেন্ড পরপর ছবি বদলাবে")
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                listOf(3, 5, 10, 15, 20).forEach { seconds ->
                    FilterChip(
                        selected = sceneInterval == seconds,
                        onClick = { onSceneIntervalChange(seconds) },
                        label = { Text("${seconds}s") }
                    )
                }
            }
            HorizontalDivider()
            Text("সাবটাইটেলের সময়: " + String.format(java.util.Locale.US, "%.1f", captionOffset) + " সেকেন্ড")
            Slider(
                value = captionOffset,
                onValueChange = onCaptionOffsetChange,
                valueRange = -1.5f..1.5f,
                steps = 29,
                modifier = Modifier.fillMaxWidth()
            )
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text("১.৫ সেকেন্ড আগে")
                Text("১.৫ সেকেন্ড পরে")
            }
            TextButton(onClick = { onCaptionOffsetChange(0f) }) { Text("সময় আগের অবস্থায় ফেরান") }
        }

        SettingsGroup(
            title = "সংরক্ষিত কণ্ঠ",
            summary = if (hasSavedVoiceProfile) "কণ্ঠ ফোনে সংরক্ষিত আছে" else "কোনো কণ্ঠ সংরক্ষিত নেই",
            expanded = expandedSection == "voice",
            onToggle = { expandedSection = if (expandedSection == "voice") "" else "voice" }
        ) {
            Text(
                if (hasSavedVoiceProfile) "আপনার কণ্ঠের নমুনা এই ফোনের ব্যক্তিগত অ্যাপ-স্টোরেজে আছে।"
                else "রেকর্ড করা কণ্ঠ সংরক্ষণ করলে এখানে দেখা যাবে।"
            )
            OutlinedButton(
                onClick = { showDeleteConfirmation = true },
                modifier = Modifier.fillMaxWidth(),
                enabled = hasSavedVoiceProfile
            ) { Text("সংরক্ষিত কণ্ঠ মুছুন") }
        }

        SettingsGroup(
            title = "অ্যাক্সেসিবিলিটি",            summary = if (announceProgress) "TalkBack-এ কাজের অগ্রগতি জানানো চালু" else "কাজের অগ্রগতি ঘোষণা বন্ধ",
            expanded = expandedSection == "accessibility",
            onToggle = { expandedSection = if (expandedSection == "accessibility") "" else "accessibility" }
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text("TalkBack-এ অগ্রগতি জানানো")
                    Text("ভিডিও তৈরি ও শেষ হওয়ার খবর কণ্ঠে শোনাবে।", style = MaterialTheme.typography.bodySmall)
                }
                Switch(checked = announceProgress, onCheckedChange = onAnnounceProgressChange)
            }
        }

        SettingsGroup(
            title = "স্ক্রিন বন্ধ থাকলেও কাজ",
            summary = "ভিডিও তৈরি চলাকালে ব্যাকগ্রাউন্ডে কাজ চালু থাকবে",
            expanded = expandedSection == "background",
            onToggle = { expandedSection = if (expandedSection == "background") "" else "background" }
        ) {
            Text("ভিডিও তৈরি শুরু হলে চলমান বিজ্ঞপ্তি ও CPU চালু রাখার ব্যবস্থা ব্যবহার হবে, যাতে স্ক্রিন বন্ধ থাকলেও কাজ চলতে পারে।")
            Text("তবে Android-এর ব্যাকগ্রাউন্ড সীমা, ব্যাটারি সেভার বা সার্ভার পুনরায় চালু হলে কাজ থেমে যেতে পারে। অ্যাপ আবার খুললে সংরক্ষিত কাজের অবস্থা পুনরায় খোঁজার চেষ্টা করবে।")
        }

        if (showDeleteConfirmation) {
            AlertDialog(
                onDismissRequest = { showDeleteConfirmation = false },
                title = { Text("সংরক্ষিত কণ্ঠ মুছবেন?") },
                text = { Text("এই ফোনে রাখা নিজের কণ্ঠের নমুনা মুছে যাবে। ডাউনলোড করা ভিডিও মুছবে না।") },
                confirmButton = {
                    TextButton(onClick = {
                        showDeleteConfirmation = false
                        onDeleteSavedFiles()
                    }) { Text("মুছে ফেলুন") }
                },
                dismissButton = {
                    TextButton(onClick = { showDeleteConfirmation = false }) { Text("বাতিল") }
                }
            )
        }
    }
}

@Composable
private fun SettingsGroup(
    title: String,
    summary: String,
    expanded: Boolean,
    onToggle: () -> Unit,
    content: @Composable ColumnScope.() -> Unit
) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.fillMaxWidth().padding(14.dp)) {
            TextButton(onClick = onToggle, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    Text(title, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Text(if (expanded) "বন্ধ করতে চাপুন" else summary, style = MaterialTheme.typography.bodySmall)
                }
            }
            if (expanded) {
                HorizontalDivider()
                Spacer(Modifier.height(10.dp))
                Column(
                    modifier = Modifier.fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(10.dp),
                    content = content
                )
            }
        }
    }
}

private fun makeTopicDraft(topic: String): String {
    val clean = topic.trim().trimEnd('।', '.', '!', '?')
    val lower = clean.lowercase()
    val body = when {
        listOf("প্রতিবন্ধী", "দৃষ্টি", "অন্ধ", "disability", "blind").any { lower.contains(it) } -> "প্রতিবন্ধী মানুষের অধিকার, মর্যাদা ও সমান সুযোগ নিশ্চিত করা আমাদের সবার দায়িত্ব। সহায়তার পাশাপাশি শিক্ষা, প্রশিক্ষণ, সহজগম্য সেবা এবং সম্মানজনক কর্মসংস্থানের সুযোগ বাড়াতে হবে। নীতি থাকলেই যথেষ্ট নয়; বাস্তবে তা কার্যকর হচ্ছে কি না সেটিও পর্যবেক্ষণ করা জরুরি।"
        listOf("চাকরি", "কর্মসংস্থান", "আয়", "কাজ", "job", "income").any { lower.contains(it) } -> "সম্মানজনক জীবনের জন্য কাজের সুযোগ অত্যন্ত গুরুত্বপূর্ণ। দক্ষতা ও যোগ্যতা থাকা সত্ত্বেও অনেক মানুষ উপযুক্ত কাজ পান না। নিয়োগে বৈষম্য কমানো, দক্ষতাভিত্তিক প্রশিক্ষণ বাড়ানো এবং কর্মক্ষেত্রকে সবার জন্য সহজগম্য করা দরকার।"
        listOf("স্বাস্থ্য", "চিকিৎসা", "হাসপাতাল", "health", "hospital").any { lower.contains(it) } -> "স্বাস্থ্যসেবা মানুষের মৌলিক প্রয়োজন। চিকিৎসার খরচ, দূরত্ব ও তথ্যের অভাব যেন বাধা না হয়, সে বিষয়ে গুরুত্ব দিতে হবে। সেবাকেন্দ্রে স্বচ্ছ তথ্য, ন্যায্য খরচ এবং রোগীর প্রতি সম্মান থাকা দরকার।"
        listOf("পরিবেশ", "গাছ", "দূষণ", "নদী", "environment").any { lower.contains(it) } -> "পরিবেশ রক্ষা সবার দায়িত্ব। বর্জ্য কমানো, গাছ লাগানো, পানি ও বিদ্যুতের অপচয় রোধ এবং দূষণ নিয়ন্ত্রণে সচেতনতা বাড়ানো জরুরি। ছোট ছোট দায়িত্বশীল পদক্ষেপ মিলেই ইতিবাচক পরিবর্তন আনতে পারে।"
        else -> "এই বিষয়টি আমাদের দৈনন্দিন জীবন ও সমাজের সঙ্গে কীভাবে সম্পর্কিত, তা বোঝা জরুরি। প্রথমে নির্ভরযোগ্য তথ্য জানা, বিভিন্ন দিক বিবেচনা করা এবং বাস্তব অভিজ্ঞতা থেকে শিক্ষা নেওয়া দরকার। সিদ্ধান্তে পৌঁছানোর আগে তথ্য যাচাই করা উচিত এবং ভিন্নমত থাকলেও পারস্পরিক সম্মান বজায় রাখা প্রয়োজন।"
    }
    return listOf("আসসালামু আলাইকুম।", "আজকের ভিডিওর বিষয়: $clean।", body, "আপনার মতামত কমেন্টে জানাতে পারেন। তথ্যটি উপকারী মনে হলে অন্যদের সঙ্গেও শেয়ার করুন। ধন্যবাদ।").joinToString("\n\n")
}
private fun sendChatMessage(baseUrl: String, transcript: List<String>): String {
    val messages = JSONArray()
    transcript.forEach { line ->
        val split = line.indexOf(": ")
        if (split > 0) {
            val label = line.substring(0, split)
            val role = if (label == "আপনি") "user" else if (label == "এআই") "assistant" else ""
            if (role.isNotEmpty()) messages.put(JSONObject().put("role", role).put("content", line.substring(split + 2)))
        }
    }
    val payload = JSONObject().put("messages", messages).toString().toByteArray(Charsets.UTF_8)
    val connection = (URL(baseUrl + "/api/chat").openConnection() as HttpURLConnection).apply {
        requestMethod = "POST"
        connectTimeout = 60000
        readTimeout = 120000
        doOutput = true
        setRequestProperty("Content-Type", "application/json; charset=utf-8")
    }
    try {
        connection.outputStream.use { it.write(payload) }
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.use { it.readBytes().toString(Charsets.UTF_8) }.orEmpty()
        if (code !in 200..299) {
            val detail = runCatching { JSONObject(body).optString("detail") }.getOrNull().orEmpty()
            throw IllegalStateException(detail.ifBlank { "AI সার্ভার উত্তর দেয়নি (HTTP $code)।" })
        }
        val answer = JSONObject(body).optString("reply").trim()
        if (answer.isBlank()) throw IllegalStateException("AI খালি উত্তর দিয়েছে।")
        return answer
    } finally {
        connection.disconnect()
    }
}


private suspend fun awaitVideoJob(
    baseUrl: String,
    jobId: String,
    onUpdate: (JSONObject) -> Unit
): JSONObject {
    var attempts = 0
    var consecutiveStatusErrors = 0
    while (attempts < 1800) {
        delay(2500)
        attempts++
        val info = try {
            withContext(Dispatchers.IO) { getJobStatus(baseUrl, jobId) }
        } catch (statusError: Exception) {
            consecutiveStatusErrors++
            if (consecutiveStatusErrors >= 4) {
                throw IllegalStateException("সার্ভারের অগ্রগতি বারবার পাওয়া যায়নি। ইন্টারনেট সংযোগ পরীক্ষা করে পরে আবার চেষ্টা করুন।", statusError)
            }
            continue
        }
        consecutiveStatusErrors = 0
        onUpdate(info)
        if (info.optString("status") == "completed" || info.optString("status") == "failed") return info
    }
    throw IllegalStateException("সার্ভার এখনো উত্তর দেয়নি। পরে আবার চেষ্টা করুন।")
}


private fun createJob(context: Context, baseUrl: String, script: String, mode: String, audioUri: Uri?, cloneConsent: Boolean, captionOffset: Float, sceneInterval: Int, voiceMode: String, voice1: String, voice2: String): JSONObject {
    // Route the user-selected slot voices into the legacy gender-specific fields too.
    // Auto and single-gender synthesis read male_voice/female_voice; dual reads voice_1/voice_2.
    val maleVoice = listOf(voice1, voice2).firstOrNull { it == "bn-BD-PradeepNeural" || it == "bn-IN-BashkarNeural" } ?: "bn-BD-PradeepNeural"
    val femaleVoice = listOf(voice1, voice2).firstOrNull { it == "bn-BD-NabanitaNeural" || it == "bn-IN-TanishaaNeural" } ?: "bn-BD-NabanitaNeural"
    val boundary = "----BanglaAI" + UUID.randomUUID().toString()
    val connection = (URL(baseUrl + "/api/jobs").openConnection() as HttpURLConnection).apply {
        requestMethod = "POST"
        connectTimeout = 30000
        readTimeout = 180000
        doOutput = true
        setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary)
    }
    try {
        BufferedOutputStream(connection.outputStream).use { output ->
            fun field(name: String, value: String) {
                output.write(("--" + boundary + "\r\n").toByteArray())
                output.write(("Content-Disposition: form-data; name=\"" + name + "\"\r\n\r\n").toByteArray())
                output.write(value.toByteArray(Charsets.UTF_8))
                output.write("\r\n".toByteArray())
            }
            field("script", script)
            field("mode", mode)
            field("voice_clone_consent", cloneConsent.toString())
            field("caption_offset", captionOffset.toString())
            field("scene_interval", sceneInterval.toString())
            field("voice_mode", voiceMode)
            field("male_voice", maleVoice)
            field("female_voice", femaleVoice)
            field("voice_1_voice", voice1)
            field("voice_2_voice", voice2)
            if (mode in listOf("audio", "clone") && audioUri != null) {
                output.write(("--" + boundary + "\r\n").toByteArray())
                output.write("Content-Disposition: form-data; name=\"audio\"; filename=\"voice-file\"\r\n".toByteArray())
                output.write("Content-Type: application/octet-stream\r\n\r\n".toByteArray())
                context.contentResolver.openInputStream(audioUri).use { input ->
                    requireNotNull(input) { "অডিও ফাইল খোলা যায়নি" }
                    input.copyTo(output)
                }
                output.write("\r\n".toByteArray())
            }
            output.write(("--" + boundary + "--\r\n").toByteArray())
        }
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
        if (body.isBlank()) {
            throw IllegalStateException("সার্ভার খালি উত্তর দিয়েছে (HTTP $code)। ফ্রি সার্ভার সাময়িকভাবে বন্ধ বা পুনরায় চালু হলে কিছুক্ষণ পর আবার চেষ্টা করুন।")
        }
        if (code !in 200..299) {
            val detail = runCatching { JSONObject(body).optString("detail") }.getOrNull().orEmpty()
            throw IllegalStateException(detail.ifBlank { "সার্ভার অনুরোধ গ্রহণ করেনি (HTTP $code)।" })
        }
        return JSONObject(body)
    } finally {
        connection.disconnect()
    }
}

private fun getJobStatus(baseUrl: String, jobId: String): JSONObject {
    val connection = (URL(baseUrl + "/api/jobs/" + jobId).openConnection() as HttpURLConnection).apply {
        requestMethod = "GET"
        connectTimeout = 15000
        readTimeout = 30000
    }
    try {
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
        if (body.isBlank()) {
            throw IllegalStateException("সার্ভারের অবস্থা খালি এসেছে (HTTP $code)। সার্ভার পুনরায় চালু হলে পরে আবার চেষ্টা করুন।")
        }
        if (code !in 200..299) {
            val detail = runCatching { JSONObject(body).optString("detail") }.getOrNull().orEmpty()
            throw IllegalStateException(detail.ifBlank { "সার্ভারের অবস্থা পাওয়া যায়নি (HTTP $code)।" })
        }
        return JSONObject(body)
    } finally {
        connection.disconnect()
    }
}


private fun getVideoReport(baseUrl: String, jobId: String): JSONObject {
    require(jobId.matches(Regex("[a-fA-F0-9]{16,64}"))) { "ভিডিওর পরিচয় পাওয়া যায়নি।" }
    val connection = (URL(baseUrl + "/api/jobs/" + jobId + "/report").openConnection() as HttpURLConnection).apply {
        requestMethod = "GET"
        connectTimeout = 15000
        readTimeout = 120000
    }
    try {
        val code = connection.responseCode
        val stream = if (code in 200..299) connection.inputStream else connection.errorStream
        val body = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
        if (body.isBlank()) {
            throw IllegalStateException("পরীক্ষার প্রতিবেদন খালি এসেছে (HTTP $code)।")
        }
        if (code !in 200..299) {
            val detail = runCatching { JSONObject(body).optString("detail") }.getOrNull().orEmpty()
            throw IllegalStateException(detail.ifBlank { "প্রতিবেদন পাওয়া যায়নি (HTTP $code)।" })
        }
        return JSONObject(body)
    } finally {
        connection.disconnect()
    }
}

private fun queueVideoDownloadIfNeeded(context: Context, baseUrl: String, jobId: String, downloadPath: String): Boolean {
    if (downloadPath.isBlank() || !downloadPath.startsWith("/")) return false
    val preferences = context.getSharedPreferences("video_download_queue", Context.MODE_PRIVATE)
    val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager

    // Reuse an active or successful download, but discard stale IDs so a
    // previous failed/removed download cannot permanently block a retry.
    val existingId = preferences.getLong(jobId, -1L)
    if (existingId >= 0L) {
        val existingStatus = try {
            manager.query(DownloadManager.Query().setFilterById(existingId)).use { cursor ->
                if (!cursor.moveToFirst()) {
                    null
                } else {
                    cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
                }
            }
        } catch (_: Exception) {
            null
        }
        if (existingStatus in setOf(
                DownloadManager.STATUS_PENDING,
                DownloadManager.STATUS_RUNNING,
                DownloadManager.STATUS_PAUSED,
                DownloadManager.STATUS_SUCCESSFUL
            )
        ) {
            return true
        }
        preferences.edit().remove(jobId).apply()
    }

    val request = DownloadManager.Request(Uri.parse(baseUrl.trim().trimEnd('/') + downloadPath))
        .setTitle("Bangla AI ভিডিও")
        .setDescription("তৈরি হওয়া ভিডিও ফোনে সংরক্ষণ হচ্ছে")
        .setMimeType("video/mp4")
        .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
        .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, "BanglaAI-" + jobId + ".mp4")
    return try {
        val downloadId = manager.enqueue(request)
        preferences.edit().putLong(jobId, downloadId).apply()
        true
    } catch (_: Exception) {
        false
    }
}

private suspend fun awaitDownloadedVideoUri(context: Context, downloadId: Long): Uri? {
    val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
    repeat(180) {
        val result = withContext(Dispatchers.IO) {
            manager.query(DownloadManager.Query().setFilterById(downloadId)).use { cursor ->
                if (!cursor.moveToFirst()) {
                    0 to null
                } else {
                    val status = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
                    val uri = if (status == DownloadManager.STATUS_SUCCESSFUL) {
                        manager.getUriForDownloadedFile(downloadId)
                    } else null
                    status to uri
                }
            }
        }
        if (result.first == DownloadManager.STATUS_FAILED) return null
        if (result.second != null) return result.second
        delay(1000)
    }
    return null
}

private fun isInternetAvailable(context: Context): Boolean {
    val manager = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
    val network = manager.activeNetwork ?: return false
    val capabilities = manager.getNetworkCapabilities(network) ?: return false
    return capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
        capabilities.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
}