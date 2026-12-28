package dev.cube

import android.app.Activity
import android.os.Bundle
import android.widget.*
import uniffi.cube.*
import java.util.concurrent.Executors

class Chat : Activity() {
    private val cube = Cube()
    private val worker = Executors.newSingleThreadExecutor()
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
        val jarvis = entry("JarvisAI token").apply { inputType = 129 }
        val omni = entry("OmniAI token").apply { inputType = 129 }
        val model = entry("Catalog model (optional)")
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
            connect.isEnabled = false
            status.text = "Checking catalogs..."
            worker.execute {
                val result = cube.connect(keys[0], keys[1], keys[2], filesDir.resolve("chat.db").path,
                    filesDir.resolve("workspace").apply { mkdirs() }.path, "default")
                runOnUiThread {
                    status.text = result
                    connect.isEnabled = true
                    if (!result.startsWith("Error:")) {
                        listOf(jarvis, omni, model, connect).forEach { panel.removeView(it) }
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
