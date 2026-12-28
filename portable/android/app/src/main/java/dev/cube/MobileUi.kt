package dev.cube

import android.content.ClipData
import android.content.ClipboardManager
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.graphics.drawable.RippleDrawable
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.InputMethodManager
import android.widget.*
import androidx.activity.ComponentActivity
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.ViewCompat
import kotlin.math.roundToInt

internal const val MATCH = ViewGroup.LayoutParams.MATCH_PARENT
internal const val WRAP = ViewGroup.LayoutParams.WRAP_CONTENT

open class MobileUi : ComponentActivity() {
    val Int.dp: Int get() = (this * resources.displayMetrics.density).roundToInt()
    val night get() = resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES
    val paper get() = Color.parseColor(if (night) "#212121" else "#FAFBFB")
    val card get() = Color.parseColor(if (night) "#303030" else "#FFFFFF")
    val ink get() = Color.parseColor(if (night) "#F5F5F5" else "#101010")
    val muted get() = Color.parseColor(if (night) "#BABABA" else "#606164")
    val soft get() = Color.parseColor(if (night) "#323232" else "#EFEFF0")
    val line get() = Color.parseColor(if (night) "#464646" else "#E2E3E5")
    val blue get() = Color.parseColor(if (night) "#89BCFF" else "#1A67C9")
    val actionBlue = Color.rgb(49, 122, 232)
    val tint get() = Color.parseColor(if (night) "#223C57" else "#E7F3FE")
    val danger get() = Color.parseColor(if (night) "#FFADAA" else "#A42520")
    val medium: Typeface = Typeface.create("sans-serif-medium", Typeface.NORMAL)

    fun install(content: View) {
        WindowCompat.setDecorFitsSystemWindows(window, false)
        val frame = FrameLayout(this).apply {
            setBackgroundColor(paper)
            addView(content, MATCH, MATCH)
        }
        ViewCompat.setOnApplyWindowInsetsListener(frame) { view, insets ->
            val safe = insets.getInsets(WindowInsetsCompat.Type.systemBars() or
                WindowInsetsCompat.Type.displayCutout() or WindowInsetsCompat.Type.ime())
            view.setPadding(safe.left, safe.top, safe.right, safe.bottom)
            insets
        }
        setContentView(frame)
    }

    fun View.pad(x: Int, y: Int = x) = setPadding(x.dp, y.dp, x.dp, y.dp)
    fun View.inset(left: Int, top: Int, right: Int, bottom: Int) =
        setPaddingRelative(left.dp, top.dp, right.dp, bottom.dp)

    fun round(fill: Int, radius: Int = 26) = GradientDrawable().apply {
        setColor(fill)
        cornerRadius = radius.dp.toFloat()
    }

    fun View.click(fill: Int = Color.TRANSPARENT, radius: Int = 24, action: () -> Unit) {
        background = RippleDrawable(ColorStateList.valueOf(if (night) 0x30FFFFFF else 0x15000000),
            round(fill, radius), round(Color.WHITE, radius))
        isFocusable = true
        setOnClickListener { action() }
    }

    fun column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
    fun row() = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
    fun LinearLayout.flex(view: View, height: Int = WRAP) {
        addView(view, if (orientation == LinearLayout.VERTICAL) LinearLayout.LayoutParams(MATCH, 0, 1f)
            else LinearLayout.LayoutParams(0, height, 1f))
    }
    fun LinearLayout.space(size: Int) {
        if (orientation == LinearLayout.VERTICAL) addView(Space(context), MATCH, size.dp)
        else addView(Space(context), size.dp, 1)
    }
    fun LinearLayout.divider() = addView(View(context).apply { setBackgroundColor(line) }, MATCH, 1.dp)
    fun scroller(content: View) = ScrollView(this).apply {
        isFillViewport = true
        clipToPadding = false
        addView(content, MATCH, WRAP)
    }
    fun label(value: CharSequence, size: Int = 16, color: Int = ink, strong: Boolean = false) = TextView(this).apply {
        text = value
        textSize = size.toFloat()
        setTextColor(color)
        if (strong) typeface = medium
        includeFontPadding = false
        setLineSpacing(0f, 1.12f)
    }
    fun TextView.oneLine() {
        maxLines = 1
        ellipsize = TextUtils.TruncateAt.END
    }
    fun icon(id: Int, color: Int = ink, size: Int = 23) = requireNotNull(getDrawable(id)).mutate().apply {
        setTint(color)
        setBounds(0, 0, size.dp, size.dp)
    }
    fun TextView.leading(id: Int, color: Int = ink, size: Int = 22, gap: Int = 13) {
        setCompoundDrawablesRelative(icon(id, color, size), null, null, null)
        compoundDrawablePadding = gap.dp
    }
    fun circle(name: String, id: Int, fill: Int = card, color: Int = ink, action: () -> Unit) =
        ImageButton(this).apply {
            contentDescription = name
            setImageDrawable(icon(id, color))
            scaleType = ImageView.ScaleType.CENTER_INSIDE
            pad(12)
            minimumWidth = 48.dp
            minimumHeight = 48.dp
            click(fill, 24, action)
            if (fill == card) elevation = 2.dp.toFloat()
        }
    fun button(value: String, fill: Int = ink, color: Int = paper, action: () -> Unit) = Button(this).apply {
        stateListAnimator = null
        isAllCaps = false
        letterSpacing = 0f
        text = value
        textSize = 16f
        typeface = medium
        setTextColor(color)
        gravity = Gravity.CENTER
        pad(20, 12)
        minimumHeight = 48.dp
        minHeight = 48.dp
        minWidth = 0
        minimumWidth = 0
        click(fill, 26, action)
    }
    fun item(name: String, id: Int = 0, color: Int = ink, bold: Boolean = true,
             fill: Int = Color.TRANSPARENT, action: () -> Unit) = label(name, 16, color, bold).apply {
        gravity = Gravity.CENTER_VERTICAL
        minimumHeight = 48.dp
        pad(12, 10)
        if (id != 0) leading(id, color)
        click(fill, 17, action)
    }
    fun entry(name: String, fill: Int = soft) = EditText(this).apply {
        hint = name
        textSize = 16f
        setTextColor(ink)
        setHintTextColor(muted)
        background = round(fill, 24)
        pad(16, 12)
        minimumHeight = 48.dp
        isSingleLine = true
        isSaveEnabled = false
        importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
    }
    fun bar(title: String, back: () -> Unit, action: View? = null) = row().apply {
        pad(14, 8)
        addView(circle("Back", R.drawable.ic_back, action = back), 48.dp, 48.dp)
        flex(label(title, 17, ink, true).apply { gravity = Gravity.CENTER; oneLine() })
        if (action != null) addView(action, 48.dp, 48.dp) else space(48)
    }
    fun copy(value: String) {
        getSystemService(ClipboardManager::class.java)?.setPrimaryClip(ClipData.newPlainText("Cube GPT", value))
        if (android.os.Build.VERSION.SDK_INT < 33) toast("Copied")
    }
    fun focus(input: EditText) {
        input.requestFocus()
        input.setSelection(input.length())
        input.post { getSystemService(InputMethodManager::class.java)?.showSoftInput(input, 0) }
    }
    fun hideKeyboard() {
        currentFocus?.let { getSystemService(InputMethodManager::class.java)?.hideSoftInputFromWindow(it.windowToken, 0) }
    }
    fun toast(message: String) = Toast.makeText(this, message, Toast.LENGTH_LONG).show()
}
