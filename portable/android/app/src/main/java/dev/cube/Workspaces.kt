package dev.cube

import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.provider.CalendarContract
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.widget.*
import androidx.core.view.isVisible
import androidx.core.widget.doAfterTextChanged

internal fun Chat.userMessage(thread: LinearLayout, value: String) {
    thread.space(18)
    thread.addView(label(value).apply {
        setTextIsSelectable(true)
        maxWidth = (resources.configuration.screenWidthDp * .78f).toInt().dp
        background = round(soft, 22)
        pad(16, 12)
    }, LinearLayout.LayoutParams(WRAP, WRAP).apply { gravity = Gravity.END })
    thread.space(14)
}

internal fun Chat.answer(thread: LinearLayout, value: String) {
    value.split("```").forEachIndexed { i, segment ->
        if (segment.isBlank()) return@forEachIndexed
        if (i % 2 == 0) {
            thread.addView(label(segment.trim()).apply {
                setTextIsSelectable(true)
                setLineSpacing(0f, 1.25f)
                pad(2, 8)
            })
        } else {
            val header = segment.substringBefore('\n').trim()
            val hasLanguage = '\n' in segment && header.matches(Regex("[a-zA-Z0-9_#+.-]{0,24}"))
            val code = (if (hasLanguage) segment.substringAfter('\n') else segment).trimEnd('\n', '\r')
            thread.addView(column().apply {
                background = round(soft, 16)
                addView(row().apply {
                    inset(14, 0, 0, 0)
                    flex(label(if (hasLanguage && header.isNotEmpty()) header else "Code", 14, muted, true))
                    addView(item("Copy code", R.drawable.ic_copy, ink, false) { copy(code) }, WRAP, WRAP)
                })
                divider()
                addView(HorizontalScrollView(context).apply {
                    addView(label(code, 14).apply {
                        typeface = Typeface.MONOSPACE
                        pad(14); setTextIsSelectable(true)
                    })
                }, MATCH, WRAP)
            }, MATCH, WRAP)
        }
    }
    thread.addView(row().apply {
        addView(circle("Copy reply", R.drawable.ic_copy, Color.TRANSPARENT, muted) { copy(value) }, 48.dp, 48.dp)
        addView(circle("Save to Library", R.drawable.ic_bookmark, Color.TRANSPARENT, muted) {
            if (!state.busy) state.bookmark(value)
        }, 48.dp, 48.dp)
    })
}

internal fun Chat.connection(host: LinearLayout) {
    host.addView(bar(if (state.connected) "Connection" else "API keys", ::back))
    val body = column().apply { pad(24, 18) }
    host.flex(scroller(body))
    with(body) {
        if (state.connected) {
            addView(label(state.model, 22, ink, true).apply { setTextIsSelectable(true) })
            space(8); addView(label(state.catalogs, 15, muted))
            space(22); addView(label("The model stays with this conversation. Start a new chat to use a different selection.", 15, muted))
            space(20); addView(button("Disconnect") { if (!state.busy) { state.disconnect(); draw() } })
            return
        }
        if (state.availableModels.isNotEmpty()) {
            addView(label("Model catalog", 23, ink, true))
            space(8)
            addView(label("Pick a model for new conversations. Existing conversations keep their saved model.", 15, muted))
            space(18)
            val picker = Spinner(context).apply {
                contentDescription = "Model catalog"
                adapter = ArrayAdapter(context, android.R.layout.simple_spinner_item, state.availableModels).apply {
                    setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
                }
                minimumHeight = 52.dp
            }
            addView(picker, MATCH, WRAP)
            space(18)
            addView(button("Connect") {
                val model = picker.selectedItem as? String ?: return@button
                state.connect(model)
                draw()
            })
            addView(button("Change provider keys", Color.TRANSPARENT, blue) {
                state.clearCatalog()
                draw()
            })
            return
        }
        addView(label("Choose a provider", 23, ink, true))
        space(8)
        addView(label("Enter a JarvisAI or OmniAI key. One is enough. Add both to use both catalogs. Keys are not saved.", 15, muted))
        fun field(title: String): EditText {
            space(18)
            addView(label(title, 14, ink, true)); space(6)
            return entry(title).apply {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
                isEnabled = !state.busy
                body.addView(this, MATCH, WRAP)
            }
        }
        val first = field("JarvisAI API key")
        val second = field("OmniAI API key")
        space(12)
        addView(button("Add API key", Color.TRANSPARENT, blue) {
            addApiKey(first, second)
        })
        space(8)
        val status = label(state.error, 15, danger).apply {
            isVisible = state.error.isNotEmpty()
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        addView(status)
        val plugins = button(if (state.configured) "Remove MCP config" else "Import MCP config (optional)",
            Color.TRANSPARENT, blue) { configure() }.apply { isEnabled = !state.busy }
        addView(plugins)
        space(8)
        val connect = button("Load models") {
            val a = first.text.toString().trim()
            val b = second.text.toString().trim()
            hideKeyboard()
            if (a == b) {
                status.text = if (a.isEmpty()) "Enter a JarvisAI or OmniAI API key."
                    else "Use a different API key for each provider."
                status.isVisible = true
            } else if (!state.busy) {
                first.text.clear(); second.text.clear()
                state.loadModels(a, b)
                draw()
            }
        }
        connect.isEnabled = !state.busy
        if (state.busy) connect.text = "Checking available models…"
        addView(connect)
    }
}

private fun Chat.addApiKey(jarvis: EditText, omni: EditText) {
    val providers = arrayOf("JarvisAI", "OmniAI")
    val provider = Spinner(this).apply {
        contentDescription = "API key provider"
        adapter = ArrayAdapter(context, android.R.layout.simple_spinner_item, providers).apply {
            setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item)
        }
    }
    val key = entry("API key").apply {
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
    }
    val body = column().apply {
        pad(20, 8)
        addView(label("Provider", 14, ink, true))
        space(6)
        addView(provider, MATCH, WRAP)
        space(14)
        addView(key, MATCH, WRAP)
    }
    val dialog = AlertDialog.Builder(this)
        .setTitle("Add API key")
        .setView(body)
        .setNegativeButton("Cancel", null)
        .setPositiveButton("Add API key", null)
        .create()
    dialog.setOnShowListener {
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val value = key.text.toString().trim()
            if (value.isEmpty()) {
                key.error = "Enter an API key."
                return@setOnClickListener
            }
            if (provider.selectedItemPosition == 0) jarvis.setText(value) else omni.setText(value)
            hideKeyboard()
            dialog.dismiss()
        }
    }
    dialog.show()
    key.post { focus(key) }
}

internal fun Chat.projects(host: LinearLayout) {
    fun create() {
        val name = entry("Project name")
        val dialog = AlertDialog.Builder(this).setTitle("New project").setView(column().apply {
            pad(20, 12); addView(name); space(10)
            addView(label("Start a Codex chat with its own set of source files.", 14, muted))
        }).setNegativeButton("Cancel", null).setPositiveButton("Create", null).show()
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
            val title = name.text.toString().trim()
            if (title.length !in 1..80) name.error = "Enter a name up to 80 characters."
            else { dialog.dismiss(); startChat(true, title) }
        }
        focus(name)
    }
    host.addView(bar("Projects", ::back, circle("Add project", R.drawable.ic_plus, action = ::create)))
    val results = column().apply { pad(18, 12) }
    val query = searchBar("Search")
    fun show() {
        results.removeAllViews()
        val projects = state.folders.filter { (_, name) -> name.contains(query.text.toString(), true) }
        if (projects.isEmpty()) {
            results.gravity = Gravity.CENTER
            results.addView(ImageView(this).apply {
                setImageDrawable(icon(R.drawable.ic_folder, ink, 24)); background = round(soft, 14); pad(11)
            }, 48.dp, 48.dp)
            results.space(18)
            results.addView(label(if (query.length() == 0) "Start your first project" else "No projects found", 17, ink, true).apply { gravity = Gravity.CENTER })
            results.space(8)
            results.addView(label("Projects keep your Codex chats and source files together on this device.", 15, muted).apply { gravity = Gravity.CENTER })
            results.space(18)
            results.addView(button("New project", action = ::create), WRAP, WRAP)
        } else {
            results.gravity = Gravity.TOP
            projects.forEach { (id, name) ->
                results.addView(item(name, R.drawable.ic_folder) {
                    if (!state.busy) { hideKeyboard(); state.open(id); draw() }
                })
            }
        }
    }
    host.addView(filters(listOf("All", "Created by you"), 0) { show() })
    host.flex(scroller(results))
    host.addView(query, LinearLayout.LayoutParams(MATCH, WRAP).apply { setMargins(14.dp, 6.dp, 14.dp, 12.dp) })
    query.doAfterTextChanged { show() }
    show()
}

internal fun Chat.sources(host: LinearLayout) {
    host.addView(bar("Project files", ::back, circle("Add file", R.drawable.ic_plus) { chooseSource() }))
    val list = column().apply { pad(20, 14) }
    list.addView(label(state.project ?: "Codex", 22, ink, true))
    list.space(10)
    list.addView(label("Choose source files to review. Codex can search the local copies and send filenames and matching excerpts to your selected model. Originals stay read-only.", 15, muted))
    list.space(20)
    for (name in state.files) list.addView(row().apply {
        flex(label(name, 16).apply { leading(R.drawable.ic_file); oneLine() })
        addView(circle("Remove $name", R.drawable.ic_close, Color.TRANSPARENT) {
            if (!state.busy) { state.source(null, name); draw() }
        }, 48.dp, 48.dp)
    })
    list.space(10)
    list.addView(button("Choose source file") { if (!state.busy) chooseSource() })
    list.space(12)
    list.addView(label("Up to 16 UTF-8 files, 512 KiB each, 2 MB total. Selecting the same name replaces its copy.", 14, muted))
    if (state.files.isNotEmpty()) {
        list.space(12)
        list.addView(item("Review these files", R.drawable.ic_code, blue) { preset("Review the selected source files for bugs and show suggested fixes.") })
    }
    host.flex(scroller(list))
}

internal fun Chat.customize(host: LinearLayout) {
    host.addView(bar("Customize", ::back))
    host.flex(scroller(column().apply {
        pad(18, 14)
        addView(label("Workspace", 17, ink, true).apply { pad(10, 12) })
        addView(item("ChatGPT Work", R.drawable.ic_spark, fill = if (!state.coding) soft else Color.TRANSPARENT) { changeMode(false) })
        addView(item("Codex", R.drawable.ic_code, fill = if (state.coding) soft else Color.TRANSPARENT) { changeMode(true) })
        space(20)
        addView(Switch(context).apply {
            text = "Show prompt suggestions"
            textSize = 16f
            setTextColor(ink)
            isChecked = state.prefs.getBoolean("suggestions", true)
            pad(10, 12); minimumHeight = 48.dp
            setOnCheckedChangeListener { _, checked -> state.prefs.edit().putBoolean("suggestions", checked).apply() }
        })
        addView(item(if (state.connected) "Connection" else "Connect", R.drawable.ic_customize) { connectPage() })
        addView(item("Plugins", R.drawable.ic_plugin) { navigate(Page.PLUGINS) })
        addView(updates.panel(), MATCH, WRAP)
    }))
}

internal fun Chat.plugins(host: LinearLayout) {
    host.addView(bar("Plugins", ::back))
    val results = column().apply { pad(18, 12) }
    val query = searchBar("Search plugins")
    fun show() {
        results.removeAllViews()
        results.addView(label("Installed", 17, ink, true).apply { pad(12, 14) })
        val tools = listOf("Web search" to "Search the web for ", "Read a web page" to "Read https://") +
            (if (state.coding) listOf("Code search" to "Find references in the source for ") else emptyList()) +
            state.plugins.map { it to "@$it " }
        results.addView(column().apply {
            background = round(soft, 22)
            val matches = tools.filter { it.first.contains(query.text.toString(), true) }
            if (matches.isEmpty()) addView(label("No matching plugins", 15, muted).apply { pad(16) })
            for ((i, tool) in matches.withIndex()) {
                if (i != 0) divider()
                addView(item(tool.first, R.drawable.ic_plugin) { preset(tool.second) }.apply { pad(16, 20) })
            }
        })
        results.space(20)
        results.addView(label("MCP servers", 17, ink, true).apply { pad(12, 10) })
        results.addView(item(when {
            state.connected -> "Manage connection"
            state.configured -> "Remove MCP config"
            else -> "Import MCP config"
        }, R.drawable.ic_customize, blue, fill = soft) { if (state.connected) connectPage() else configure() })
    }
    host.flex(scroller(results))
    host.addView(query, LinearLayout.LayoutParams(MATCH, WRAP).apply { setMargins(12.dp, 6.dp, 12.dp, 12.dp) })
    query.doAfterTextChanged { show() }
    show()
}

internal fun Chat.explore(host: LinearLayout) {
    host.addView(bar("Explore", ::back))
    val body = column().apply { pad(16, 10) }
    body.addView(item("Plugins", R.drawable.ic_plugin) { navigate(Page.PLUGINS) })
    body.space(20)
    body.addView(label("Plan a task with ${state.mode}", 26, ink, true).apply { gravity = Gravity.CENTER; pad(20, 18) })
    val ideas = if (state.coding) listOf("Review recent code", "Explain a function", "Debug a test failure", "Plan a refactor") else listOf(
        "Find something fun for my weekend", "Find new research worth my time", "Suggest a great weekend read",
        "Help me plan ahead for birthdays", "Plan my dinners for the week", "Help me learn a language", "Suggest what to watch")
    body.addView(column().apply {
        background = round(soft, 24)
        for ((index, idea) in ideas.withIndex()) {
            if (index > 0) divider()
            val icons = intArrayOf(R.drawable.ic_spark, R.drawable.ic_search, R.drawable.ic_library, R.drawable.ic_write)
            addView(item(idea, icons[index % icons.size], ink, false) { preset("$idea. ") }.apply { pad(18, 20) })
        }
    })
    host.flex(scroller(body))
    host.addView(row().apply {
        pad(16, 10); gravity = Gravity.END
        addView(button("New task", actionBlue, Color.WHITE) {
            val title = entry("Task title")
            AlertDialog.Builder(this@explore).setTitle("New task").setView(column().apply {
                pad(18, 8); addView(title); space(10)
                addView(label("Set the time and recurrence in your calendar. This creates a reminder on your device.", 14, muted))
            }).setPositiveButton("Open calendar") { _, _ ->
                try {
                    startActivity(Intent(Intent.ACTION_INSERT, CalendarContract.Events.CONTENT_URI)
                        .putExtra(CalendarContract.Events.TITLE, title.text.toString()))
                } catch (_: ActivityNotFoundException) { toast("No calendar app is installed.") }
            }.setNegativeButton("Cancel", null).show()
        }, WRAP, WRAP)
    })
}

internal fun Chat.remote(host: LinearLayout) {
    host.addView(bar("Remote", ::back))
    val url = entry("https://…").apply {
        inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
        setText(state.prefs.getString("remote", ""))
    }
    host.flex(scroller(column().apply {
        gravity = Gravity.CENTER_HORIZONTAL
        pad(32, 28)
        addView(ImageView(context).apply { setImageDrawable(icon(R.drawable.ic_remote)) }, 58.dp, 58.dp)
        space(18)
        addView(label("Set up Remote", 23, ink, true))
        space(10)
        addView(label("Open your existing remote desktop service in your browser.", 17, muted).apply { gravity = Gravity.CENTER })
        space(32)
        addView(label("Desktop link", 15, ink, true), MATCH, WRAP)
        space(8); addView(url, MATCH, WRAP)
        space(12)
        addView(label("Use the HTTPS home page of your service. Cube GPT stores the link locally. Sign in with the service in your browser.", 14, muted), MATCH, WRAP)
        space(24)
        addView(button("Open desktop link") {
            val uri = Uri.parse(url.text.toString().trim())
            if (uri.scheme != "https" || uri.host.isNullOrBlank() || uri.userInfo != null || uri.query != null || uri.fragment != null) {
                url.error = "Use an HTTPS link without sign-in details or query parameters."
            } else try {
                startActivity(Intent(Intent.ACTION_VIEW, uri))
                state.prefs.edit().putString("remote", uri.toString()).apply()
            } catch (_: ActivityNotFoundException) { toast("No web browser is installed.") }
        }, MATCH, WRAP)
        addView(button("Forget link", Color.TRANSPARENT, blue) { state.prefs.edit().remove("remote").apply(); url.text.clear() }, MATCH, WRAP)
    }))
}
