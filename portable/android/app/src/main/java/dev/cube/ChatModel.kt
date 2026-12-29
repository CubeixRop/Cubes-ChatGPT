package dev.cube

import android.app.Application
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.viewModelScope
import java.io.File
import java.util.UUID
import java.util.concurrent.Executors
import uniffi.cube.*

internal enum class Page { HOME, CONNECT, PROJECTS, FILES, IMAGES, LIBRARY, CUSTOMIZE, EXPLORE, PLUGINS, REMOTE }
internal data class Saved(val key: String, val title: String, val image: File?, val favorite: Boolean)

/** Only the last workspace and local content survive process death. The provider pool lives here
 * across rotations. Every call into Rust and every document read runs on the same worker. */
internal class ChatModel(private val app: Application, private val savedState: SavedStateHandle) : AndroidViewModel(app) {
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private val cube by lazy { Cube() }
    private val database = app.filesDir.resolve("chat.db").path
    private val config = app.filesDir.resolve("mcp.json")
    private val library = app.filesDir.resolve("library")
    val prefs = app.getSharedPreferences("mobile", 0)
    private val projects = app.getSharedPreferences("projects", 0)
    private val drafts = mutableMapOf<String, String>()
    val folders get() = projects.all.map { it.key to it.value.toString() }.sortedBy { it.second.lowercase() }
    val project get() = projects.getString(chat, null)
    var chat = prefs.getString("active", "default")!!
        private set
    val coding get() = chat.startsWith("codex-")
    val mode get() = if (coding) "Codex" else "ChatGPT"
    var draft: String
        get() = drafts[chat].orEmpty()
        set(value) { if (value.isEmpty()) drafts.remove(chat) else drafts[chat] = value }
    var imageDraft = ""
    var page = Page.HOME
    var returnTo = Page.HOME
    var model = ""
        private set
    var catalogs = ""
        private set
    val connected get() = model.isNotEmpty()
    var effortLevels = effortLabels.keys.toList()
        private set
    private val effortKey get() = "effort:$chat"
    val effort: String? get() = prefs.getString(effortKey, null)?.takeIf { it in effortLevels }
    fun selectEffort(level: String?) {
        if (busy || (level != null && level !in effortLevels)) return
        prefs.edit().putString(effortKey, level).apply()
    }
    private fun updateEfforts(levels: List<String>) {
        effortLevels = if (connected) levels else effortLabels.keys.toList()
        if (connected && prefs.contains(effortKey) && effort == null) {
            prefs.edit().remove(effortKey).apply()
            notice = "Saved effort unavailable for this model. Using Auto."
        }
    }
    var history: List<ThreadEntry> = emptyList()
    var turns: List<ChatTurn> = emptyList()
    var files: List<String> = emptyList()
    var plugins: List<String> = emptyList()
    var configured = false
    var saved: List<Saved> = emptyList()
    var busy = false
    var pending = ""
    var stream = ""
    var error = ""
    var changed: (() -> Unit)? = null
    var delta: ((String) -> Unit)? = null
    var speak: ((String) -> Unit)? = null
    var spokenRequest = false
    var notice = ""
    var pickerChat: String? = null
    private var closed = false

    val updater = AndroidUpdates(app, viewModelScope)

    // Android 11 can kill the caller when the user grants install permission. Bind the
    // continuation to this task and the exact verified asset the user selected.
    var pendingInstall: AndroidRelease?
        get() = AndroidRelease.decode(savedState.get<String>("pendingInstall"))
        set(value) { savedState["pendingInstall"] = value?.encode() }

    init {
        open(chat)
        if (pendingInstall == null) updater.requestCheck()
    }

    private fun folder(id: String): File {
        require(id.matches(Regex("[a-zA-Z0-9_-]{1,128}")))
        return if (id.startsWith("codex-")) app.filesDir.resolve("sources/$id") else app.filesDir.resolve("workspace")
    }

    private fun <T> runJob(failure: String, job: () -> T, done: (T) -> Unit) {
        if (busy) return
        busy = true
        error = ""
        worker.execute {
            val result = runCatching(job)
            main.post {
                if (!closed) {
                    busy = false
                    result.onSuccess(done).onFailure {
                        error = failure
                        if (pending.isNotEmpty()) {
                            if (draft.isBlank()) draft = pending
                            pending = ""
                            spokenRequest = false
                        }
                    }
                    changed?.invoke()
                }
            }
        }
    }

    private data class Snapshot(val chats: List<ThreadEntry>, val turns: List<ChatTurn>,
                                val files: List<String>, val model: String, val efforts: List<String>,
                                val servers: List<String>?, val saved: List<Saved>)
    private fun servers(): List<String>? {
        if (!config.isFile) return null
        return runCatching { org.json.JSONObject(config.readText()).getJSONObject("mcpServers").keys().asSequence().toList() }
            .getOrDefault(emptyList())
    }
    private fun snapshot(id: String): Snapshot {
        val root = folder(id)
        val coding = id.startsWith("codex-")
        val chats = cube.recentChats(database, coding)
        val transcript = cube.transcript(database, id)
        val names = if (coding) root.list()?.filterNot { it.startsWith('.') }?.sorted().orEmpty() else emptyList()
        val plugins = servers()
        val items = listSaved()
        // Switch last: a failed read or unavailable pin must leave the previous conversation active.
        val newModel = if (connected) cube.switchChat(id, root.path) else ""
        return Snapshot(chats, transcript, names, newModel, cube.effortLevels(), plugins, items)
    }

    fun open(id: String, next: Page = Page.HOME, name: String? = null) {
        runJob("Could not open this chat. Check the saved model or disconnect to read offline.", { snapshot(id) }) { s ->
            if (name != null) projects.edit().putString(id, name).apply()
            chat = id
            history = s.chats
            turns = s.turns
            files = s.files
            model = s.model
            updateEfforts(s.efforts)
            configured = s.servers != null
            plugins = s.servers.orEmpty()
            saved = s.saved
            prefs.edit().putString("active", id).putString(mode, id).apply()
            page = next
            spokenRequest = false
        }
    }
    fun switch(coding: Boolean, next: Page = Page.HOME) = open(if (coding)
        prefs.getString("Codex", "codex-default")!! else prefs.getString("ChatGPT", "default")!!, next)
    fun newChat(coding: Boolean = this.coding, project: String? = null) =
        open((if (coding) "codex-" else "chat-") + UUID.randomUUID(), name = project)

    private var catalog: Catalog? = null
    var availableModels = emptyList<String>()
        private set
    fun clearCatalog() {
        catalog?.close()
        catalog = null
        availableModels = emptyList()
    }
    fun loadModels(jarvis: String, omni: String) {
        if (busy || connected) return
        clearCatalog()
        runJob("No catalog available. Check your key and connection.", {
            val discovered = discoverModels(jarvis, omni)
            discovered to discovered.models()
        }) { (discovered, models) ->
            catalog = discovered
            availableModels = models
        }
    }
    fun connect(selected: String) {
        if (busy || selected !in availableModels) return
        val loaded = catalog ?: return
        catalog = null
        availableModels = emptyList()
        runJob("Could not open this conversation. Load the catalog again.", {
            try {
                cube.connect(loaded, selected, database, folder(chat).apply { mkdirs() }.path, chat) to cube.effortLevels()
            } finally { loaded.close() }
        }) { (result, levels) ->
            if (result.startsWith("Error:")) error = result.removePrefix("Error: ")
            else {
                model = result.substringBeforeLast(" | ")
                catalogs = result.substringAfterLast(" | ")
                page = returnTo
                notice = "$model · $catalogs"
                updateEfforts(levels)
            }
        }
    }
    fun disconnect() = runJob("Unable to disconnect.", { cube.disconnect() }) {
        model = ""
        updateEfforts(emptyList())
        catalogs = ""
        page = Page.HOME
        notice = "Disconnected"
    }
    fun send() {
        val request = draft.trim()
        if (!connected || busy || request.isEmpty()) return
        val selectedEffort = effort
        pending = request
        draft = ""
        stream = ""
        runJob("Message interrupted. Check your connection and try again.", {
            val status = cube.askWithEffort(request, selectedEffort, object : Sink {
                override fun push(text: String) {
                    main.post {
                        if (!closed) {
                            stream += text
                            delta?.invoke(text)
                        }
                    }
                }
            })
            Triple(status, cube.transcript(database, chat), cube.recentChats(database, coding))
        }) { (status, rows, chats) ->
            turns = rows
            history = chats
            error = status
            if (status.isNotEmpty() && stream.isBlank() && draft.isBlank()) draft = request
            if (spokenRequest && stream.isNotBlank()) speak?.invoke(stream)
            spokenRequest = false
            pending = ""
            stream = ""
        }
    }

    private fun bytes(uri: Uri, limit: Int): ByteArray {
        require(uri.scheme == "content")
        return requireNotNull(app.contentResolver.openInputStream(uri)).use { input ->
            val buffer = ByteArray(limit + 1)
            var count = 0
            while (count < buffer.size) {
                val n = input.read(buffer, count, buffer.size - count)
                if (n <= 0) break
                count += n
            }
            require(count in 1..limit)
            buffer.copyOf(count)
        }
    }
    private fun File.replaceWith(data: ByteArray) {
        parentFile?.mkdirs()
        val stage = File.createTempFile(".part", null, parentFile)
        try { stage.writeBytes(data); check(stage.renameTo(this)) } finally { stage.delete() }
    }
    fun mcp(uri: Uri?) {
        if (connected) return
        runJob("Choose a valid MCP configuration up to 64 KiB.", {
            if (uri == null) check(config.delete()) else {
                val data = bytes(uri, 65536)
                require(cube.checkMcp(data.decodeToString(throwOnInvalidSequence = true)))
                config.replaceWith(data)
            }
            servers()
        }) { names -> configured = names != null; plugins = names.orEmpty() }
    }
    fun source(uri: Uri?, remove: String? = null) {
        if (!coding || (uri != null && pickerChat != chat)) return
        val root = folder(chat)
        runJob("Choose a UTF-8 source file up to 512 KiB. Each project holds up to 16 files (2 MB).", {
            if (uri == null) {
                require(remove != null && remove in files)
                check(root.resolve(remove).delete())
            } else {
                val name = app.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                    ?.use { if (it.moveToFirst()) it.getString(0) else null } ?: kotlin.error("Missing name")
                require(name.matches(Regex("[A-Za-z0-9_][A-Za-z0-9_. -]{0,110}\\.(rs|kt|java|py|cs|md|ts|tsx|js|c|cpp|h|go|css|html|swift)")))
                require(!name.contains(".min.", true) && !name.contains(".generated.", true))
                val data = bytes(uri, 512 * 1024)
                require('\u0000' !in data.decodeToString(throwOnInvalidSequence = true))
                val others = root.listFiles().orEmpty().filter { it.name != name }
                require(others.size < 16 && others.sumOf { it.length() } + data.size <= 2_000_000L)
                root.resolve(name).replaceWith(data)
            }
            if (connected) cube.switchChat(chat, root.path)
            root.list().orEmpty().sorted()
        }) { names ->
            files = names
            if (names.isNotEmpty() && project == null) projects.edit().putString(chat, names.first()).apply()
        }
    }
    private fun listSaved(): List<Saved> = library.listFiles().orEmpty().filter { it.extension == "txt" }
        .sortedByDescending { it.lastModified() }.map { file ->
            val key = file.nameWithoutExtension
            Saved(key, file.readText(), library.resolve("$key.img").takeIf { it.isFile }, prefs.getBoolean("star-$key", false))
        }
    private fun save(title: String, data: ByteArray? = null): List<Saved> {
        val key = UUID.randomUUID().toString()
        if (data != null) {
            val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeByteArray(data, 0, data.size, opts)
            require(opts.outWidth in 1..16384 && opts.outHeight in 1..16384)
            library.resolve("$key.img").replaceWith(data)
        }
        library.resolve("$key.txt").replaceWith(title.toByteArray())
        return listSaved()
    }
    fun bookmark(answer: String) = runJob("Could not save reply.", { save(answer) }) {
        saved = it
        notice = "Saved to Library"
    }
    fun importImage(uri: Uri) = runJob("Choose a photo up to 12 MiB.", {
        save("Imported photo", bytes(uri, 12 * 1024 * 1024))
    }) { saved = it }
    fun generate() {
        val prompt = imageDraft.trim()
        if (prompt.isEmpty() || !connected || coding) return
        runJob("Could not create an image. Check your connection and the selected model’s image support.", {
            save(prompt, cube.createImage(prompt))
        }) { saved = it; imageDraft = ""; page = Page.LIBRARY }
    }
    fun favorite(entry: Saved) {
        prefs.edit().putBoolean("star-${entry.key}", !entry.favorite).apply()
        saved = saved.map { if (it.key == entry.key) it.copy(favorite = !it.favorite) else it }
        changed?.invoke()
    }
    override fun onCleared() {
        closed = true
        clearCatalog()
        changed = null
        delta = null
        speak = null
        worker.execute { cube.close() }
        worker.shutdown()
        super.onCleared()
    }
}
