package dev.cube

import android.content.Context
import android.content.pm.ApplicationInfo
import android.content.pm.PackageInfo
import android.content.pm.PackageManager
import android.os.Build
import androidx.work.Constraints
import androidx.work.Data
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequest
import androidx.work.PeriodicWorkRequest
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import org.json.JSONArray
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

private const val MAX_APK = 128L * 1024 * 1024
private val stable = Regex("v([1-9][0-9]{0,4})\\.(0|[1-9][0-9]?)\\.(0|[1-9][0-9]?)")
private val checksum = Regex("sha256:([0-9a-f]{64})")
private val assetHosts = setOf("github.com", "release-assets.githubusercontent.com",
    "objects.githubusercontent.com", "github-releases.githubusercontent.com")
private fun ByteArray.hex() = joinToString("") { "%02x".format(it) }

// The managed Windows updater owns /latest. Match the Android tag and exact asset instead.
internal data class AndroidRelease(val version: String, val code: Int, val bytes: Long, val sha: String) {
    val name get() = "Cube-GPT-$version-android-arm64.apk"
    fun url(context: Context) = "${context.getString(R.string.update_assets)}/v$version/$name"
    fun file(context: Context) = File(context.cacheDir, "updates/$name")
    fun encode() = "$version|$bytes|$sha"

    companion object {
        private fun parse(tag: String, size: Long, hash: String): AndroidRelease? {
            val (major, minor, patch) = stable.matchEntire(tag)?.destructured ?: return null
            val code = major.toInt() * 10000 + minor.toInt() * 100 + patch.toInt()
            if (code <= BuildConfig.VERSION_CODE || size !in 1..MAX_APK) return null
            val sha = checksum.matchEntire(hash)?.groupValues?.get(1) ?: return null
            return AndroidRelease(tag.drop(1), code, size, sha)
        }
        fun decode(data: String?): AndroidRelease? {
            val fields = data?.split('|') ?: return null
            if (fields.size != 3) return null
            return parse("v${fields[0]}", fields[1].toLongOrNull() ?: return null, "sha256:${fields[2]}")
        }
        fun newest(context: Context, releases: JSONArray): AndroidRelease? {
            var best: AndroidRelease? = null
            for (i in 0 until releases.length()) {
                val r = releases.optJSONObject(i) ?: continue
                if (r.optBoolean("draft", true) || r.optBoolean("prerelease", true)) continue
                val tag = r.optString("tag_name")
                val assets = r.optJSONArray("assets") ?: continue
                for (j in 0 until assets.length()) {
                    val a = assets.optJSONObject(j) ?: continue
                    val candidate = parse(tag, a.optLong("size"), a.optString("digest")) ?: continue
                    if (a.optString("state") != "uploaded" || a.optString("name") != candidate.name ||
                        a.optString("browser_download_url") != candidate.url(context)) continue
                    if (candidate.code > (best?.code ?: 0)) best = candidate
                }
            }
            return best
        }
    }
}

@Suppress("DEPRECATION")
private fun PackageInfo.signer(): String? {
    val certs = if (Build.VERSION.SDK_INT >= 28) signingInfo?.apkContentsSigners else signatures
    val cert = certs?.singleOrNull() ?: return null
    return MessageDigest.getInstance("SHA-256").digest(cert.toByteArray()).hex()
}

// Verification runs off the UI thread, including a fresh check immediately before handing the
// file to Android. The package installer also enforces the installed package's signing identity.
@Suppress("DEPRECATION")
internal fun AndroidRelease.verify(context: Context, file: File) {
    require(file.isFile && file.length() == bytes)
    val hash = MessageDigest.getInstance("SHA-256")
    file.inputStream().buffered().use { stream ->
        val block = ByteArray(65536)
        while (true) {
            val n = stream.read(block)
            if (n == -1) break
            hash.update(block, 0, n)
        }
    }
    require(hash.digest().hex() == sha)
    val flags = if (Build.VERSION.SDK_INT >= 28) PackageManager.GET_SIGNING_CERTIFICATES else PackageManager.GET_SIGNATURES
    val pm = context.packageManager
    val installed = pm.getPackageInfo(context.packageName, flags)
    val archive = requireNotNull(pm.getPackageArchiveInfo(file.absolutePath, flags))
    require(archive.packageName == context.packageName && archive.versionName == version)
    val actual = if (Build.VERSION.SDK_INT >= 28) archive.longVersionCode else archive.versionCode.toLong()
    require(actual == code.toLong() && actual > BuildConfig.VERSION_CODE)
    val pin = context.getString(R.string.update_certificate)
    require(installed.signer() == pin && archive.signer() == pin)
    val appFlags = requireNotNull(archive.applicationInfo).flags
    require(appFlags and ApplicationInfo.FLAG_TEST_ONLY == 0)
    require(BuildConfig.DEBUG || appFlags and ApplicationInfo.FLAG_DEBUGGABLE == 0)
}

internal object AndroidUpdates {
    private const val PERIODIC = "cube.android.periodic"
    private const val OPEN = "cube.android.open"
    private const val MANUAL = "cube.android.manual"
    val lock = Any()
    fun prefs(context: Context) = context.getSharedPreferences("android-updates", Context.MODE_PRIVATE)
    fun ready(context: Context) = AndroidRelease.decode(prefs(context).getString("ready", null))
        ?.takeIf { it.file(context).length() == it.bytes }

    fun schedule(context: Context) {
        val prefs = prefs(context)
        val manager = WorkManager.getInstance(context)
        if (!prefs.getBoolean("auto", true)) {
            manager.cancelUniqueWork(PERIODIC)
            manager.cancelUniqueWork(OPEN)
            return
        }
        val connected = Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
        manager.enqueueUniquePeriodicWork(PERIODIC, ExistingPeriodicWorkPolicy.KEEP,
            PeriodicWorkRequest.Builder(AndroidUpdateWorker::class.java, 12, TimeUnit.HOURS)
                .setInitialDelay(12, TimeUnit.HOURS).setConstraints(connected).build())
        if (due(context)) manager.enqueueUniqueWork(OPEN, ExistingWorkPolicy.KEEP,
            OneTimeWorkRequest.Builder(AndroidUpdateWorker::class.java).setConstraints(connected).build())
    }
    fun due(context: Context): Boolean {
        val p = prefs(context)
        if (p.contains("ready") && ready(context) == null) return true
        return p.getInt("checkedCode", 0) != BuildConfig.VERSION_CODE ||
            System.currentTimeMillis() - p.getLong("checkedAt", 0) !in 0L until TimeUnit.HOURS.toMillis(6)
    }
    fun manual(context: Context) {
        WorkManager.getInstance(context).enqueueUniqueWork(MANUAL, ExistingWorkPolicy.KEEP,
            OneTimeWorkRequest.Builder(AndroidUpdateWorker::class.java)
                .setInputData(Data.Builder().putBoolean("manual", true).build()).build())
    }
}

class AndroidUpdateWorker(context: Context, args: WorkerParameters) : Worker(context, args) {
    private val app = applicationContext
    private val prefs = AndroidUpdates.prefs(app)
    private val manual = inputData.getBoolean("manual", false)

    // A new connection for each hop keeps chat credentials completely out of updater requests.
    private fun <T> fetch(address: String, limit: Long, read: (InputStream) -> T): T {
        var url = URL(address)
        repeat(5) {
            check(!isStopped)
            require(url.userInfo == null && ((url.protocol == "https" && url.port in listOf(-1, 443) &&
                (url.host == "api.github.com" || url.host in assetHosts)) ||
                (BuildConfig.DEBUG && url.protocol == "http" && url.host == "127.0.0.1")))
            val conn = url.openConnection() as HttpURLConnection
            try {
                conn.instanceFollowRedirects = false
                conn.connectTimeout = 12000
                conn.readTimeout = 30000
                conn.useCaches = false
                conn.setRequestProperty("User-Agent", "Cube-GPT-Android/${BuildConfig.VERSION_NAME}")
                conn.setRequestProperty("Accept-Encoding", "identity")
                when (conn.responseCode) {
                    301, 302, 303, 307, 308 -> url = URL(url, requireNotNull(conn.getHeaderField("Location")))
                    200 -> {
                        require(conn.contentLengthLong <= limit)
                        return conn.inputStream.buffered().use(read)
                    }
                    else -> error("Update service unavailable")
                }
            } finally { conn.disconnect() }
        }
        error("Too many redirects")
    }
    private fun copy(input: InputStream, output: java.io.OutputStream, limit: Long) {
        val buffer = ByteArray(65536)
        var count = 0L
        while (true) {
            check(!isStopped)
            val n = input.read(buffer)
            if (n < 0) break
            count += n
            require(count <= limit)
            output.write(buffer, 0, n)
        }
    }
    private fun checkForUpdate() {
        val dir = File(app.cacheDir, "updates")
        val previous = AndroidUpdates.ready(app)
        dir.listFiles()?.filter { it != previous?.file(app) }?.forEach { it.delete() }
        if (previous == null) prefs.edit().remove("ready").apply()
        val limit = 8L * 1024 * 1024
        val releases = fetch(app.getString(R.string.update_feed), limit) { input ->
            val bytes = ByteArrayOutputStream()
            copy(input, bytes, limit)
            JSONArray(bytes.toString("UTF-8"))
        }
        val next = AndroidRelease.newest(app, releases)
        check(!isStopped)
        if (next == null) {
            previous?.file(app)?.delete()
            prefs.edit().remove("ready").remove("later").putString("status", "current").apply()
            return
        }
        if (previous != next) {
            prefs.edit().putString("status", "downloading").apply()
            check(dir.mkdirs() || dir.isDirectory)
            val stage = File.createTempFile("download-", ".apk", dir)
            try {
                fetch(next.url(app), next.bytes) { stream ->
                    stage.outputStream().use { copy(stream, it, next.bytes) }
                }
                prefs.edit().putString("status", "verifying").apply()
                next.verify(app, stage)
                check(!isStopped && stage.renameTo(next.file(app)))
                if (previous != null && previous.name != next.name) previous.file(app).delete()
            } finally { stage.delete() }
        } else {
            try { next.verify(app, next.file(app)) } catch (e: Exception) {
                next.file(app).delete()
                prefs.edit().remove("ready").apply()
                throw e
            }
        }
        val changes = prefs.edit().putString("ready", next.encode()).putString("status", "ready")
        if (manual || next != previous) changes.remove("later")
        changes.apply()
    }
    override fun doWork(): Result = synchronized(AndroidUpdates.lock) {
        if (isStopped || (!manual && (!prefs.getBoolean("auto", true) || !AndroidUpdates.due(app))))
            return@synchronized Result.success()
        prefs.edit().putString("status", "checking").apply()
        try {
            checkForUpdate()
            prefs.edit().putLong("checkedAt", System.currentTimeMillis())
                .putInt("checkedCode", BuildConfig.VERSION_CODE).apply()
            Result.success()
        } catch (e: Exception) {
            prefs.edit().putString("status", if (isStopped) "idle" else "failed").apply()
            if (!manual && !isStopped && e is java.io.IOException && runAttemptCount < 2) Result.retry()
            else Result.success()
        }
    }
}
