package dev.cube

import android.app.Dialog
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.drawable.ColorDrawable
import android.graphics.drawable.InsetDrawable
import android.view.Gravity
import android.view.View
import android.view.Window
import android.widget.SeekBar
import android.widget.TextView
import androidx.core.view.ViewCompat

internal val effortLabels = linkedMapOf(
    "low" to "Low", "medium" to "Medium", "high" to "High", "xhigh" to "Extra High",
    "max" to "Max", "ultra" to "Ultra", "persistent" to "Persistent"
)

private fun Chat.refreshEffortButton(view: TextView) {
    val name = state.effort?.let(effortLabels::get)
    view.text = name ?: "Effort"
    view.contentDescription = "Model effort: ${name ?: "Auto"}"
    view.setTextColor(if (name == null) muted else blue)
}

internal fun Chat.effortButton() = label("", 14, muted, true).apply {
    tag = "effort-button"
    gravity = Gravity.CENTER
    maxWidth = (resources.configuration.screenWidthDp / 3).coerceAtMost(120).dp
    minimumWidth = 48.dp
    pad(6, 0)
    oneLine()
    setCompoundDrawablesRelative(null, null, icon(R.drawable.ic_down, muted, 14), null)
    compoundDrawablePadding = 3.dp
    refreshEffortButton(this)
    click { showEffort() }
    isEnabled = !state.busy
}

// Keep the native SeekBar gestures, keyboard controls and accessibility actions.
// The six stops are drawn at the same positions Android uses for tracking touches.
private class EffortBar(private val host: Chat, private val levels: List<String>) : SeekBar(host) {
    private val brush = Paint(Paint.ANTI_ALIAS_FLAG)
    private val unit = resources.displayMetrics.density
    var active: String? = null
        set(value) {
            field = value
            val index = levels.indexOf(value)
            if (index >= 0) progress = index
            ViewCompat.setStateDescription(this, value?.let(effortLabels::get) ?: "Auto")
            invalidate()
        }
    init {
        contentDescription = "Model effort slider"
        layoutDirection = View.LAYOUT_DIRECTION_LTR
        max = levels.lastIndex
        keyProgressIncrement = 1
        thumb = null
        progressDrawable = null
        background = null
        val inset = (17 * unit).toInt()
        setPadding(inset, 0, inset, 0)
    }
    override fun onDraw(canvas: Canvas) {
        val mid = height / 2f
        val radius = 15f * unit
        val index = levels.indexOf(active)
        val end = if (active == "persistent") levels.lastIndex else index
        val length = width - paddingLeft - paddingRight
        fun x(i: Int) = paddingLeft + length * i.toFloat() / levels.lastIndex
        fun track(color: Int, until: Float) {
            brush.color = color
            canvas.drawRoundRect(0f, mid - radius, until, mid + radius, radius, radius, brush)
        }
        track(if (host.night) 0xff454545.toInt() else 0xffe2e5e9.toInt(), width.toFloat())
        if (end >= 0) track(0xff0787ff.toInt(), x(end) + radius)
        for (i in levels.indices) {
            brush.color = if (i <= end || host.night) 0x55ffffff else 0x55000000
            canvas.drawCircle(x(i), mid, 2.5f * unit, brush)
        }
        if (index >= 0) {
            brush.color = 0x17000000
            canvas.drawCircle(x(index), mid + unit, 18f * unit, brush)
            brush.color = Color.WHITE
            canvas.drawCircle(x(index), mid, 17f * unit, brush)
        }
    }
}

internal fun Chat.showEffort() {
    if (state.busy || effortDialog?.isShowing == true) return
    hideKeyboard()
    val dialog = Dialog(this)
    effortDialog = dialog
    dialog.requestWindowFeature(Window.FEATURE_NO_TITLE)
    val sheet = column().apply { background = round(card, 21); pad(12, 10) }
    val heading = label("", 18, blue, true).apply {
        gravity = Gravity.CENTER
        accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
    }
    val modelLink = label((state.model.ifBlank { "Choose model" }) + "  ›", 14, muted).apply {
        gravity = Gravity.CENTER
        oneLine()
        contentDescription = if (state.connected) "Model: ${state.model}" else "Choose model"
        click { dialog.dismiss(); connectPage() }
    }
    val levels = state.effortLevels.filter { it != "persistent" }
    val slider = if (levels.size > 1) EffortBar(this, levels) else null
    val only = levels.singleOrNull()?.let { label(effortLabels.getValue(it), 16, blue, true) }
    var previous = state.effort?.takeIf { it in levels }
    val infinity = android.widget.ImageButton(this).apply {
        contentDescription = "Persistent effort"
        pad(13)
        isFocusable = true
    }
    fun refresh() {
        val value = state.effort
        val persistent = value == "persistent"
        heading.text = value?.let(effortLabels::get) ?: "Auto"
        slider?.active = value
        only?.isSelected = value != null && value == levels.singleOrNull()
        infinity.isSelected = persistent
        infinity.background = InsetDrawable(round(if (persistent) actionBlue else if (night) Color.WHITE else soft, 18), 6.dp)
        infinity.setImageDrawable(icon(R.drawable.ic_persistent, if (persistent) Color.WHITE else Color.DKGRAY, 22))
        window.decorView.findViewWithTag<TextView>("effort-button")?.let { refreshEffortButton(it) }
    }
    fun select(value: String?) {
        if (value != "persistent") previous = value
        state.selectEffort(value)
        refresh()
    }
    val reset = circle("Reset effort to Auto", R.drawable.ic_effort_reset, Color.TRANSPARENT, muted) { select(null) }
    sheet.addView(row().apply {
        space(48)
        flex(column().apply {
            gravity = Gravity.CENTER
            addView(heading, MATCH, WRAP)
            modelLink.minimumHeight = 30.dp
            addView(modelLink, MATCH, WRAP)
        })
        addView(reset, 48.dp, 48.dp)
    }, MATCH, WRAP)
    sheet.addView(row().apply {
        gravity = Gravity.CENTER
        if (slider != null) {
            slider.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                override fun onProgressChanged(bar: SeekBar, position: Int, user: Boolean) {
                    if (user) select(levels[position])
                }
                override fun onStartTrackingTouch(bar: SeekBar) = Unit
                override fun onStopTrackingTouch(bar: SeekBar) {
                    select(levels[bar.progress])
                }
            })
            flex(slider, 48.dp)
        } else if (only != null) {
            only.gravity = Gravity.CENTER
            only.click(tint) { select(levels.single()) }
            flex(only, 48.dp)
        }
        if ("persistent" in state.effortLevels) {
            infinity.setOnClickListener { select(if (state.effort == "persistent") previous else "persistent") }
            addView(infinity, 48.dp, 48.dp)
        } else if (levels.isEmpty()) {
            addView(label("This model sets its own effort.", 14, muted).apply { gravity = Gravity.CENTER }, MATCH, 48.dp)
        }
    }, MATCH, WRAP)
    refresh()
    dialog.setContentView(sheet)
    dialog.setCanceledOnTouchOutside(true)
    dialog.setOnDismissListener { effortDialog = null }
    dialog.show()
    dialog.window?.apply {
        setBackgroundDrawable(ColorDrawable(Color.TRANSPARENT))
        setGravity(Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL)
        setDimAmount(.23f)
        attributes = attributes.apply { y = 12.dp }
        setLayout(minOf(336, resources.configuration.screenWidthDp - 24).dp, WRAP)
    }
}
