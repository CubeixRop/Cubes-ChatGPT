package dev.cube

import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.ColorDrawable
import android.os.Bundle
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.widget.*
import androidx.activity.addCallback
import androidx.activity.result.contract.ActivityResultContracts.*
import androidx.activity.viewModels
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged
import androidx.drawerlayout.widget.DrawerLayout

class Chat : MobileUi() {
    internal val state by viewModels<ChatModel>()
    internal val updates = UpdateUi(this)
    private lateinit var drawer: DrawerLayout
    private lateinit var main: LinearLayout
    private lateinit var sidebar: LinearLayout
    private lateinit var messages: ScrollView
    private lateinit var composer: EditText
    private var streaming: TextView? = null
    private var menu: PopupWindow? = null
    internal var effortDialog: android.app.Dialog? = null
    private var tts: TextToSpeech? = null
    private var speechReady = false
    private var speakAfter = false
    private var lastDraft = ""
    private var oldPage = Page.HOME
    private val document = registerForActivityResult(OpenDocument()) { uri ->
        if (uri != null && state.coding && state.pickerChat == state.chat) {
            state.source(uri)
            draw()
        }
    }
    private val mcp = registerForActivityResult(OpenDocument()) { uri ->
        if (uri != null) { state.mcp(uri); draw() }
    }
    private val photo = registerForActivityResult(OpenDocument()) { uri ->
        if (uri != null) { state.importImage(uri); draw() }
    }
    private val speech = registerForActivityResult(StartActivityForResult()) { result ->
        val words = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        if (result.resultCode == RESULT_OK && !words.isNullOrBlank()) {
            val value = "$lastDraft $words".trim()
            composer.setText(value)
            composer.setSelection(value.length)
            if (speakAfter && state.connected && state.page == Page.HOME) {
                state.spokenRequest = true
                submit()
            }
        }
    }
    private fun dictate(conversation: Boolean) {
        if (conversation && !state.connected) { connectPage(); return }
        lastDraft = composer.text.toString()
        speakAfter = conversation
        if (conversation && tts == null) tts = TextToSpeech(applicationContext) { speechReady = it == TextToSpeech.SUCCESS }
        try {
            speech.launch(Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_PROMPT, if (conversation) "Speak to ${state.mode}" else "Dictate a message"))
        } catch (_: ActivityNotFoundException) { toast("Install an Android speech recognizer to use the microphone.") }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        drawer = DrawerLayout(this).apply {
            setScrimColor(0x80000000.toInt())
            setDrawerElevation(1.dp.toFloat())
            setDrawerTitle(Gravity.START, "Conversations")
            addDrawerListener(object : DrawerLayout.SimpleDrawerListener() {
                override fun onDrawerOpened(drawerView: View) { hideKeyboard() }
            })
        }
        main = column().apply { setBackgroundColor(paper); isFocusableInTouchMode = true }
        sidebar = column().apply { setBackgroundColor(card); inset(19, 8, 19, 12) }
        drawer.addView(main, DrawerLayout.LayoutParams(MATCH, MATCH))
        val width = (resources.configuration.screenWidthDp * .8f).toInt().coerceAtMost(364)
        drawer.addView(sidebar, DrawerLayout.LayoutParams(width.dp, MATCH, Gravity.START))
        install(drawer)
        onBackPressedDispatcher.addCallback(this) {
            when {
                drawer.isDrawerVisible(Gravity.START) -> drawer.closeDrawers()
                state.page != Page.HOME -> back()
                else -> moveTaskToBack(true)
            }
        }
        state.changed = { draw() }
        state.delta = { part ->
            val follow = !messages.canScrollVertically(1)
            streaming?.append(part)
            if (follow) toBottom()
        }
        state.speak = { text ->
            if (speechReady) tts?.speak(text.take(TextToSpeech.getMaxSpeechInputLength()), TextToSpeech.QUEUE_FLUSH, null, "reply")
            else toast("Speech playback is unavailable on this device.")
        }
        draw()
    }
    override fun onStart() {
        super.onStart()
        updates.start()
    }
    override fun onStop() {
        updates.stop()
        super.onStop()
    }
    override fun onDestroy() {
        menu?.dismiss()
        effortDialog?.dismiss()
        state.changed = null
        state.speak = null
        state.delta = null
        tts?.shutdown()
        super.onDestroy()
    }

    internal fun navigate(page: Page) {
        if (state.busy) return
        hideKeyboard()
        drawer.closeDrawer(Gravity.START, false)
        state.error = ""
        if (state.page == Page.CONNECT && page != Page.CONNECT) state.clearCatalog()
        state.page = page
        draw()
    }
    internal fun back() = navigate(when (state.page) {
        Page.CONNECT -> state.returnTo
        Page.PLUGINS -> Page.EXPLORE
        else -> Page.HOME
    })
    internal fun connectPage() {
        if (state.page != Page.CONNECT) state.returnTo = state.page
        navigate(Page.CONNECT)
    }
    internal fun startChat(code: Boolean = state.coding, project: String? = null) {
        if (state.busy) return
        hideKeyboard()
        drawer.closeDrawer(Gravity.START, false)
        state.newChat(code, project)
        draw()
    }
    internal fun changeMode(code: Boolean, next: Page = Page.HOME) {
        if (state.busy) return
        drawer.closeDrawer(Gravity.START, false)
        hideKeyboard()
        state.switch(code, next)
        draw()
    }
    internal fun preset(value: String) {
        if (state.busy) return
        state.draft = value
        navigate(Page.HOME)
        focus(composer)
    }
    internal fun chooseSource() {
        state.pickerChat = state.chat
        document.launch(arrayOf("*/*"))
    }
    internal fun chooseImage() = photo.launch(arrayOf("image/*"))
    internal fun configure() {
        if (state.connected) { toast("Disconnect before changing plugins."); return }
        if (state.configured) { state.mcp(null); draw() }
        else mcp.launch(arrayOf("application/json", "text/plain"))
    }
    internal fun draw() {
        if (isDestroyed || isFinishing) return
        val page = state.page
        if (page != oldPage) hideKeyboard()
        oldPage = page
        drawer.setDrawerLockMode(if (page == Page.HOME && !state.busy) DrawerLayout.LOCK_MODE_UNLOCKED else DrawerLayout.LOCK_MODE_LOCKED_CLOSED)
        main.removeAllViews()
        streaming = null
        if (state.busy && state.pending.isEmpty()) main.addView(ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            isIndeterminate = true
        }, MATCH, 4.dp)
        if (state.error.isNotEmpty() && page != Page.CONNECT) main.addView(label(state.error, 14, danger).apply {
            pad(20, 8); accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        })
        when (page) {
            Page.HOME -> {
                drawDrawer()
                home()
            }
            Page.CONNECT -> connection(main)
            Page.IMAGES -> images(main)
            Page.LIBRARY -> library(main)
            Page.FILES -> sources(main)
            Page.PROJECTS -> projects(main)
            Page.CUSTOMIZE -> customize(main)
            Page.EXPLORE -> explore(main)
            Page.PLUGINS -> plugins(main)
            Page.REMOTE -> remote(main)
        }
        if (state.notice.isNotEmpty()) { toast(state.notice); state.notice = "" }
    }

    private fun home() {
        val top = row().apply { pad(14, 8) }
        top.addView(circle("Open sidebar", R.drawable.ic_menu) {
            if (!state.busy) { hideKeyboard(); drawer.openDrawer(Gravity.START) }
        }, 48.dp, 48.dp)
        top.space(8)
        val pill = label(state.mode, 17, if (night) ink else blue, true).apply {
            pad(14, 9)
            gravity = Gravity.CENTER
            minimumHeight = 48.dp
            oneLine()
            setCompoundDrawablesRelative(icon(if (state.coding) R.drawable.ic_code else R.drawable.ic_spark,
                if (night) ink else blue, 17), null, icon(R.drawable.ic_down, if (night) muted else blue, 15), null)
            compoundDrawablePadding = 7.dp
            contentDescription = "Switch workspace: ${state.mode}"
            click(if (night) soft else tint) { if (!state.busy) workspaceMenu(this) }
        }
        top.flex(row().apply { addView(pill, WRAP, WRAP) })
        top.addView(effortButton(), WRAP, 48.dp)
        top.space(6)
        top.addView(circle("New chat", R.drawable.ic_bubble) { startChat() }, 48.dp, 48.dp)
        main.addView(top, MATCH, WRAP)
        main.addView(updates.panel(), LinearLayout.LayoutParams(MATCH, WRAP).apply { setMargins(14.dp, 0, 14.dp, 0) })
        if (state.connected || state.project != null) main.addView(label(
            listOfNotNull(state.project, state.model.takeIf { it.isNotEmpty() }).joinToString("  ·  "), 14, muted
        ).apply {
            pad(20, 8); gravity = Gravity.CENTER; oneLine()
            click { if (state.coding) navigate(Page.FILES) else connectPage() }
        })
        val thread = column().apply { inset(18, 0, 18, 8) }
        val empty = state.turns.isEmpty() && state.pending.isEmpty()
        if (empty) {
            thread.gravity = Gravity.BOTTOM
            if (state.prefs.getBoolean("suggestions", true)) {
                fun suggestion(title: String, id: Int, tap: () -> Unit) = thread.addView(
                    item(title, id, muted, false, action = tap).apply { minimumHeight = 50.dp; pad(6, 10) }, MATCH, WRAP)
                if (state.coding) {
                    suggestion(if (state.files.isEmpty()) "Add project files" else "Project files (${state.files.size})", R.drawable.ic_folder) { navigate(Page.FILES) }
                    suggestion("Review code", R.drawable.ic_code) { preset("Review the selected source for bugs and suggest fixes. ") }
                    suggestion("Write tests", R.drawable.ic_write) { preset("Write tests for ") }
                } else {
                    suggestion("Learn something", R.drawable.ic_learn) { preset("Teach me about ") }
                    suggestion("Create an image", R.drawable.ic_image) { navigate(Page.IMAGES) }
                    suggestion("Write or edit", R.drawable.ic_write) { preset("Help me write ") }
                }
            }
        } else {
            state.turns.forEach { turn ->
                userMessage(thread, turn.user)
                if (turn.answer.isNotBlank()) answer(thread, turn.answer)
                else thread.addView(label("No reply saved", 14, muted).apply { pad(4, 10) })
            }
            if (state.pending.isNotEmpty()) {
                userMessage(thread, state.pending)
                streaming = label(state.stream, 16).apply { hint = "Thinking…"; setHintTextColor(muted); pad(2, 10) }
                thread.addView(streaming)
            }
        }
        messages = scroller(thread)
        main.flex(messages)
        if (state.coding && !empty) main.addView(item(state.project ?: "Project files", R.drawable.ic_folder, muted, false) {
            navigate(Page.FILES)
        }.apply { oneLine() })
        main.addView(compose(false), MATCH, WRAP)
        toBottom()
    }
    private fun toBottom() {
        val scroll = messages
        scroll.post { scroll.scrollTo(0, scroll.getChildAt(0).height) }
    }
    private fun workspaceMenu(anchor: View) {
        hideKeyboard()
        val box = column().apply { background = round(card, 18); pad(6) }
        val popup = PopupWindow(box, minOf(302, resources.configuration.screenWidthDp - 36).dp, WRAP, true).apply {
            setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
            elevation = 12.dp.toFloat()
            isOutsideTouchable = true
        }
        fun option(title: String, subtitle: String, code: Boolean) {
            val active = code == state.coding
            box.addView(row().apply {
                pad(12, 11)
                flex(column().apply {
                    addView(label(title, 16, ink, true))
                    space(3)
                    addView(label(subtitle, 14, muted))
                })
                if (active) addView(ImageView(context).apply {
                    setImageDrawable(icon(R.drawable.ic_check, ink, 20)); contentDescription = "Selected: $title"
                }, 26.dp, 26.dp)
                click(radius = 14) { popup.dismiss(); if (!active) changeMode(code) }
            }, MATCH, WRAP)
        }
        option("ChatGPT Work", "Create, learn, and explore", false)
        option("Codex", "Build, debug, and ship", true)
        menu = popup
        popup.showAsDropDown(anchor, 0, 4.dp)
    }

    internal fun compose(image: Boolean): View {
        val outer = row().apply { inset(12, 4, 12, 12); clipChildren = false; clipToPadding = false }
        val box = row().apply {
            background = round(card, 27)
            elevation = 5.dp.toFloat()
            gravity = Gravity.BOTTOM
            pad(2)
        }
        box.addView(circle(if (image) "Image library" else "More options", if (image) R.drawable.ic_image else R.drawable.ic_plus,
            Color.TRANSPARENT) {
            if (image) navigate(Page.LIBRARY) else additions()
        }, 48.dp, 48.dp)
        val field = entry(if (image) "Describe an image" else "Ask ${state.mode}", Color.TRANSPARENT).apply {
            if (image) tag = "image-prompt"
            isSingleLine = false
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            maxLines = 6
            gravity = Gravity.CENTER_VERTICAL
            pad(0, 12)
            setText(if (image) state.imageDraft else state.draft)
            setSelection(length())
        }
        composer = field
        box.flex(field)
        box.addView(circle("Dictate", R.drawable.ic_mic, Color.TRANSPARENT) { dictate(false) }, 48.dp, 48.dp)
        val send = circle("Send", R.drawable.ic_send, Color.TRANSPARENT, Color.WHITE) {
            when {
                state.busy -> return@circle
                !image && field.text.isBlank() -> dictate(true)
                !state.connected -> connectPage()
                image -> { hideKeyboard(); state.generate(); draw() }
                else -> submit()
            }
        }
        fun refresh() {
            val voice = !image && field.text.isBlank()
            send.isEnabled = !state.busy && (!image || field.text.isNotBlank())
            send.contentDescription = if (voice) "Voice chat" else if (image) "Generate image" else "Send"
            send.setImageDrawable(icon(if (voice) R.drawable.ic_voice else R.drawable.ic_send, Color.WHITE))
            send.alpha = if (send.isEnabled) 1f else .36f
            send.background = android.graphics.drawable.InsetDrawable(round(actionBlue, 20), 5.dp)
        }
        refresh()
        field.doAfterTextChanged {
            if (image) state.imageDraft = it.toString() else state.draft = it.toString()
            refresh()
        }
        box.addView(send, 48.dp, 48.dp)
        outer.addView(box, MATCH, WRAP)
        return outer
    }
    private fun submit() {
        if (state.busy || state.draft.isBlank()) return
        if (!state.connected) { connectPage(); return }
        hideKeyboard()
        state.send()
        draw()
    }
    private fun additions() {
        if (state.busy) return
        val list = column().apply { pad(12) }
        val dialog = AlertDialog.Builder(this).setView(list).create()
        fun choice(text: String, icon: Int, action: () -> Unit) = list.addView(item(text, icon) {
            dialog.dismiss(); action()
        })
        if (state.coding) choice("Project files", R.drawable.ic_folder) { navigate(Page.FILES) }
        else choice("Create an image", R.drawable.ic_images) { navigate(Page.IMAGES) }
        choice("Model effort", R.drawable.ic_customize) { showEffort() }
        choice("Search the web", R.drawable.ic_search) { preset("Search the web for ${state.draft}") }
        choice("Library", R.drawable.ic_library) { navigate(Page.LIBRARY) }
        choice("Plugins", R.drawable.ic_plugin) { navigate(Page.PLUGINS) }
        choice(if (state.connected) "Connection" else "Connect", R.drawable.ic_customize) { connectPage() }
        dialog.window?.apply { setGravity(Gravity.BOTTOM); setBackgroundDrawable(round(card, 26)) }
        dialog.show()
    }

    private fun drawDrawer() {
        sidebar.removeAllViews()
        val history = column()
        fun filter(query: String) {
            history.removeAllViews()
            val items = state.history.filter { it.title.contains(query, ignoreCase = true) }
            for (entry in items) history.addView(item(entry.title.replace('\n', ' '), bold = false,
                fill = if (entry.chat == state.chat) soft else Color.TRANSPARENT) {
                if (!state.busy) {
                    hideKeyboard()
                    drawer.closeDrawer(Gravity.START, false)
                    state.open(entry.chat)
                    draw()
                }
            }.apply { oneLine() }, MATCH, WRAP)
            if (items.isEmpty()) history.addView(label(if (query.isBlank()) "No recent chats" else "No results", 15, muted).apply { pad(12, 20) })
        }
        val search = entry("Search chats").apply { isVisible = false; doAfterTextChanged { filter(it.toString()) } }
        sidebar.addView(row().apply {
            flex(label(state.mode, 22, ink, true).apply { pad(12, 10) })
            addView(circle("Search chats", R.drawable.ic_search) {
                search.isVisible = !search.isVisible
                if (search.isVisible) focus(search) else { search.text.clear(); hideKeyboard() }
            }, 48.dp, 48.dp)
        })
        sidebar.addView(search)
        val list = column().apply {
            space(12)
            addView(item("Images", R.drawable.ic_images) { if (state.coding) changeMode(false, Page.IMAGES) else navigate(Page.IMAGES) })
            addView(item("Library", R.drawable.ic_library) { navigate(Page.LIBRARY) })
            addView(item("Customize", R.drawable.ic_customize) { navigate(Page.CUSTOMIZE) })
            addView(item("Projects", R.drawable.ic_folder) { navigate(Page.PROJECTS) })
            addView(item("Remote", R.drawable.ic_remote) { navigate(Page.REMOTE) })
            addView(item("Explore", R.drawable.ic_explore) { navigate(Page.EXPLORE) })
            space(14); divider(); space(16)
        }
        filter("")
        search.doAfterTextChanged { list.isVisible = it.isNullOrBlank() }
        sidebar.flex(scroller(column().apply { addView(list); addView(history) }))
        sidebar.addView(row().apply {
            inset(10, 8, 4, 0)
            addView(button("Chat", actionBlue, Color.WHITE) { startChat() }.apply {
                leading(R.drawable.ic_new_chat, Color.WHITE, 20, 8)
                contentDescription = "Start new chat"
            }, WRAP, WRAP)
            flex(Space(context))
            addView(button("CG", if (state.connected) actionBlue else tint, if (state.connected) Color.WHITE else blue) { connectPage() }.apply {
                pad(0); textSize = 13f
                contentDescription = if (state.connected) "Connection" else "Connect"
            }, 48.dp, 48.dp)
        }, MATCH, WRAP)
    }
}
