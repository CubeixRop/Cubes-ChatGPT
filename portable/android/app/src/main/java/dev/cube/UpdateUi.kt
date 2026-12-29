package dev.cube

import android.content.Intent
import android.content.SharedPreferences
import android.net.Uri
import android.provider.Settings
import android.view.View
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.Switch
import androidx.core.content.FileProvider
import androidx.lifecycle.DefaultLifecycleObserver
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.concurrent.TimeUnit

// Update only this panel. Rebuilding the entire chat would drop focus and clear the key form.
internal class UpdateUi(private val chat: Chat) : DefaultLifecycleObserver,
    SharedPreferences.OnSharedPreferenceChangeListener {
    private val updater get() = chat.state.updater
    private val prefs get() = updater.prefs
    private var verifying = false
    override fun onStart(owner: LifecycleOwner) {
        prefs.registerOnSharedPreferenceChangeListener(this)
        update()
    }
    override fun onStop(owner: LifecycleOwner) = prefs.unregisterOnSharedPreferenceChangeListener(this)
    override fun onResume(owner: LifecycleOwner) = resumeInstall()
    override fun onSharedPreferenceChanged(p: SharedPreferences?, key: String?) = update()
    private fun update() {
        chat.window.decorView.findViewWithTag<LinearLayout>("android-updates")?.let { render(it) }
    }
    fun panel() = chat.column().apply {
        tag = "android-updates"
        render(this)
    }
    private fun render(panel: LinearLayout): Unit = with(chat) {
        panel.removeAllViews()
        val settings = state.page == Page.CUSTOMIZE
        val release = updater.ready()
        val status = prefs.getString("status", "idle")
        val running = verifying || status in listOf("checking", "downloading", "verifying")
        val deferred = prefs.getLong("later", 0) > System.currentTimeMillis()
        panel.visibility = if (settings || (release != null && !deferred && !running)) View.VISIBLE else View.GONE
        if (panel.visibility != View.VISIBLE) return@with
        with(panel) {
            if (settings) {
                space(14)
                divider()
                addView(label("Cube GPT ${BuildConfig.VERSION_NAME}", 17, ink, true).apply { pad(10, 12) })
                addView(Switch(context).apply {
                    text = "Automatic updates"
                    textSize = 16f
                    setTextColor(ink)
                    isChecked = prefs.getBoolean("auto", true)
                    pad(10, 8); minimumHeight = 48.dp
                    setOnCheckedChangeListener { _, enabled ->
                        updater.setAutomatic(enabled)
                    }
                }, MATCH, WRAP)
                addView(label("Check and download when the app launches.", 14, muted).apply { pad(10, 4) })
                val message = when {
                    verifying -> "Verifying update…"
                    status == "checking" -> "Checking for updates…"
                    status == "downloading" -> "Downloading update…"
                    status == "verifying" -> "Verifying update…"
                    status == "failed" -> "Update check or verification failed. Try again."
                    release != null -> "Verified update ready: ${release.version}"
                    status == "current" -> "You’re up to date."
                    else -> "Android confirms installation."
                }
                addView(row().apply {
                    pad(10, 2)
                    if (running) addView(ProgressBar(context), 22.dp, 22.dp)
                    flex(label(message, 14, muted).apply { pad(if (running) 10 else 0, 6) })
                })
                addView(item("Check for updates", R.drawable.ic_effort_reset, blue) {
                    updater.requestCheck(manual = true)
                }.apply { isEnabled = !running })
            }
            if (release != null && !running) {
                addView(row().apply {
                    background = round(tint, 18)
                    pad(8, 2)
                    flex(item("Install ${release.version}", color = blue) { install() }.apply { isEnabled = !state.busy })
                    if (!settings) addView(item("Later", color = muted, bold = false) {
                        prefs.edit().putLong("later", System.currentTimeMillis() + TimeUnit.DAYS.toMillis(1)).apply()
                    }, WRAP, WRAP)
                }, MATCH, WRAP)
                addView(label("Updating closes the app. Save any unsent drafts first.", 13, muted).apply { pad(12, 5) })
            }
        }
    }
    private fun install() {
        if (verifying || chat.state.busy) return
        chat.state.pendingInstall = updater.ready() ?: return
        if (chat.packageManager.canRequestPackageInstalls()) {
            resumeInstall()
        } else {
            try {
                chat.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${chat.packageName}")))
            } catch (_: android.content.ActivityNotFoundException) {
                chat.state.pendingInstall = null
                chat.toast("Open Android settings and allow installs from Cube GPT.")
            }
        }
    }

    // The task may be restored before its chat finishes loading, or vice versa.
    // Only the user's Install action can create a continuation. Never check the feed here.
    fun resumeInstall() {
        val release = chat.state.pendingInstall ?: return
        if (verifying || chat.state.busy || !chat.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) return
        if (!chat.packageManager.canRequestPackageInstalls()) {
            chat.state.pendingInstall = null
            chat.toast("Allow installs from Cube GPT to finish the update.")
            return
        }
        verifying = true
        update()
        chat.lifecycleScope.launch {
            val file = release.file(chat)
            val valid = withContext(Dispatchers.IO) { updater.verifyForInstall(release) }
            verifying = false
            update()
            if (!valid) {
                chat.state.pendingInstall = null
                chat.toast("Update verification failed. Check for updates again.")
                return@launch
            }
            if (!chat.lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED) || chat.state.busy) return@launch
            chat.state.pendingInstall = null
            try {
                val uri = FileProvider.getUriForFile(chat, "${chat.packageName}.updates", file)
                chat.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
            } catch (_: RuntimeException) {
                chat.toast("Android could not open the installer. Check install permissions and try again.")
            }
        }
    }
}
