package dev.cube

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.widget.*
import uniffi.cube.*
import java.util.concurrent.Executors

class Chat : Activity() {
    private val cube = Cube()
    private val worker = Executors.newSingleThreadExecutor()
    private val config get() = filesDir.resolve("mcp.json")
    private lateinit var mcp: Button
    private fun updateMcpLabel() {
        mcp.text = if (config.isFile) "Remove MCP config" else "Import MCP config (optional)"
    }
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != 1 || resultCode != RESULT_OK) return
        val uri = data?.data ?: return
        mcp.isEnabled = false
        worker.execute {
            val result = runCatching {
                val bytes = requireNotNull(contentResolver.openInputStream(uri)).use { stream ->
                    val buffer = ByteArray(65537)
                    var size = 0
                    while (size < buffer.size) {
                        val n = stream.read(buffer, size, buffer.size - size)
                        if (n <= 0) break
                        size += n
                    }
                    require(size in 1..65536)
                    buffer.copyOf(size)
                }
                org.json.JSONObject(String(bytes, Charsets.UTF_8)).getJSONObject("mcpServers")
                config.writeBytes(bytes)
            }
            runOnUiThread {
                mcp.isEnabled = true
                updateMcpLabel()
                if (result.isFailure) Toast.makeText(this, "Choose an MCP JSON file up to 64 KiB", Toast.LENGTH_LONG).show()
            }
        }
    }
    override fun onCreate(state: Bundle?) {
        super.onCreate(state)
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(32, 72, 32, 64)
        }
        setContentView(panel)
        val status = TextView(this).apply { text = "Cube GPT"; textSize = 21f }
        panel.addView(status)
        fun entry(label: String) = EditText(this).apply {
            hint = label
            isSingleLine = true
            panel.addView(this)
        }
        fun apiKey(label: String) = entry(label).apply {
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
            isSaveEnabled = false
            importantForAutofill = android.view.View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
        }
        val jarvis = apiKey("JarvisAI API key")
        val omni = apiKey("OmniAI API key")
        val model = entry("Catalog model (optional)")
        mcp = Button(this).apply {
            setOnClickListener {
                if (config.isFile) {
                    config.delete()
                    updateMcpLabel()
                } else {
                    startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                        type = "application/json"
                        addCategory(Intent.CATEGORY_OPENABLE)
                    }, 1)
                }
            }
        }
        updateMcpLabel()
        panel.addView(mcp)
        val connect = Button(this).apply { text = "Connect both providers" }
        panel.addView(connect)
        val transcript = TextView(this).apply { textSize = 16f; setTextIsSelectable(true) }
        val scroll = ScrollView(this).apply { addView(transcript) }
        panel.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        val input = entry("Message")
        val send = Button(this).apply { text = "Send"; isEnabled = false }
        panel.addView(send)
        connect.setOnClickListener {
            val keys = listOf(jarvis, omni, model).map { it.text.toString().trim() }
            if (keys[0].isEmpty() || keys[1].isEmpty() || keys[0] == keys[1]) {
                status.text = "Enter a different API key for each provider."
                return@setOnClickListener
            }
            connect.isEnabled = false
            mcp.isEnabled = false
            status.text = "Checking catalogs..."
            worker.execute {
                val result = cube.connect(keys[0], keys[1], keys[2], filesDir.resolve("chat.db").path,
                    filesDir.resolve("workspace").apply { mkdirs() }.path, "default")
                runOnUiThread {
                    status.text = result
                    connect.isEnabled = true
                    mcp.isEnabled = true
                    if (!result.startsWith("Error:")) {
                        jarvis.text.clear()
                        omni.text.clear()
                        listOf(jarvis, omni, model, mcp, connect).forEach { panel.removeView(it) }
                        send.isEnabled = true
                    }
                }
            }
        }
        send.setOnClickListener {
            val message = input.text.toString()
            if (message.isBlank()) return@setOnClickListener
            input.text.clear()
            transcript.append("\nYou: $message\n\nCube: ")
            send.isEnabled = false
            worker.execute {
                val error = cube.ask(message, object : Sink {
                    override fun push(text: String) = runOnUiThread {
                        transcript.append(text)
                        scroll.post { scroll.fullScroll(ScrollView.FOCUS_DOWN) }
                    }
                })
                runOnUiThread { transcript.append("$error\n"); send.isEnabled = true }
            }
        }
    }
    override fun onDestroy() {
        worker.execute { cube.close() }
        worker.shutdown()
        super.onDestroy()
    }
}
