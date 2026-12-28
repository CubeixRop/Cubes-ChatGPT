package dev.cube

import android.app.AlertDialog
import android.graphics.*
import android.graphics.drawable.GradientDrawable
import android.view.Gravity
import android.view.View
import android.widget.*
import androidx.core.widget.doAfterTextChanged
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File

internal fun Chat.searchBar(name: String) = entry(name, card).apply {
    leading(R.drawable.ic_search, muted)
    elevation = 4.dp.toFloat()
    imeOptions = android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH
}

internal fun Chat.filters(titles: List<String>, active: Int, selected: (Int) -> Unit): View {
    val tabs = row().apply { pad(16, 6) }
    fun bind(index: Int) {
        tabs.removeAllViews()
        titles.forEachIndexed { i, title ->
            tabs.addView(button(title, if (index == i) line else Color.TRANSPARENT,
                if (index == i) ink else muted) { bind(i); selected(i) }.apply {
                isSelected = index == i
                pad(16, 8)
            }, WRAP, WRAP)
            tabs.space(5)
        }
    }
    bind(active)
    return HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; addView(tabs) }
}

private fun Chat.grid(items: List<View>): LinearLayout = column().apply {
    items.chunked(2).forEach { cells ->
        addView(row().apply {
            val height = ((resources.configuration.screenWidthDp - 44) / 2).coerceIn(124, 320).dp
            flex(cells.first(), height)
            space(10)
            flex(cells.getOrNull(1) ?: Space(context), height)
        }, MATCH, WRAP)
        space(10)
    }
}

private fun Chat.tile(title: String, action: () -> Unit) = FrameLayout(this).apply {
    contentDescription = title
    background = round(soft, 26)
    clipToOutline = true
    foreground = android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(0x30FFFFFF), null, null)
    isFocusable = true
    setOnClickListener { action() }
}

internal fun Chat.images(host: LinearLayout) {
    host.addView(bar("Images", ::back))
    val list = column().apply { pad(16, 10) }
    list.addView(label("Create an image", 17, ink, true).apply { pad(0, 12) })
    val samples = listOf(
        Triple("Stickers", R.drawable.art_stickers, "A sheet of colorful, die-cut stickers of "),
        Triple("Diagram", R.drawable.art_diagram, "A clear hand-drawn educational diagram explaining "),
        Triple("Blueprint", R.drawable.art_plan, "A detailed architectural floor plan of "),
        Triple("Interior", R.drawable.art_room, "A cozy, sunlit room with "),
        Triple("Landscape", R.drawable.art_landscape, "A sweeping mountain landscape at dusk with "),
        Triple("Poster", R.drawable.art_poster, "A playful screen-printed travel poster for ")
    )
    list.addView(grid(samples.map { (title, artwork, prompt) ->
        tile(title) {
            val field = host.findViewWithTag<EditText>("image-prompt")
            field.setText(prompt)
            focus(field)
        }.apply {
            addView(ImageView(context).apply {
                scaleType = ImageView.ScaleType.CENTER_CROP
                setImageResource(artwork)
            }, MATCH, MATCH)
            addView(label(title, 16, Color.WHITE, true).apply {
                background = GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, intArrayOf(0, 0xC0000000.toInt()))
                inset(14, 36, 14, 15)
            }, FrameLayout.LayoutParams(MATCH, WRAP, Gravity.BOTTOM))
        }
    }))
    list.addView(label("Uses your selected model’s image tool when available. Images are saved in Library.", 14, muted).apply { pad(4, 12) })
    host.flex(scroller(list))
    host.addView(compose(true))
}

private fun Chat.displayImage(view: ImageView, source: File, maxEdge: Int) {
    lifecycleScope.launch {
        val bitmap = withContext(Dispatchers.IO) {
            val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeFile(source.path, options)
            var sample = 1
            while (maxOf(options.outHeight, options.outWidth) / sample > maxEdge) sample *= 2
            options.inSampleSize = sample
            options.inJustDecodeBounds = false
            BitmapFactory.decodeFile(source.path, options)
        }
        view.setImageBitmap(bitmap)
    }
}

private fun Chat.showSaved(entry: Saved) {
    val content = column().apply { pad(18) }
    entry.image?.let { file ->
        val photo = ImageView(this).apply { adjustViewBounds = true; maxHeight = (resources.configuration.screenHeightDp / 2).dp }
        displayImage(photo, file, 2048)
        content.addView(photo, MATCH, WRAP)
    }
    content.addView(label(entry.title).apply { pad(0, 12); setTextIsSelectable(true) })
    AlertDialog.Builder(this).setView(scroller(content))
        .setPositiveButton(if (entry.favorite) "Unfavorite" else "Favorite") { _, _ -> state.favorite(entry) }
        .setNeutralButton("Copy text") { _, _ -> copy(entry.title) }
        .setNegativeButton("Close", null).show()
}

internal fun Chat.library(host: LinearLayout) {
    host.addView(bar("Library", ::back, circle("Import photo", R.drawable.ic_plus) { chooseImage() }))
    val list = column().apply { pad(16, 10) }
    val search = searchBar("Search Space")
    var tab = 0
    fun update() {
        list.removeAllViews()
        val selected = state.saved.filter { it.title.contains(search.text.toString(), true) && (tab != 1 || it.favorite) }
        val items = if (tab == 0) selected.sortedByDescending { it.favorite }.take(10) else selected
        list.gravity = if (items.isEmpty()) Gravity.CENTER else Gravity.TOP
        if (items.isEmpty()) {
            list.addView(ImageView(this).apply { setImageDrawable(icon(R.drawable.ic_library)); background = round(soft, 14); pad(10) }, 48.dp, 48.dp)
            list.space(14)
            list.addView(label(when {
                search.length() > 0 -> "No matches"
                tab == 1 -> "No favorites yet"
                else -> "Your library is empty"
            }, 18, ink, true).apply { gravity = Gravity.CENTER })
            list.addView(label("Save a reply, create an image or add a photo from this device.", 15, muted).apply { gravity = Gravity.CENTER; pad(18, 12) })
            list.addView(button("Add photo") { chooseImage() }, WRAP, WRAP)
            return
        }
        list.addView(grid(items.map { entry ->
            tile(entry.title.take(48)) { showSaved(entry) }.apply {
                if (entry.image != null) {
                    val image = ImageView(context).apply { scaleType = ImageView.ScaleType.CENTER_CROP }
                    addView(image, MATCH, MATCH)
                    displayImage(image, entry.image, 680)
                } else addView(label(entry.title, 15).apply { pad(16); maxLines = 6; ellipsize = android.text.TextUtils.TruncateAt.END })
                if (entry.favorite) addView(ImageView(context).apply {
                    setImageDrawable(icon(R.drawable.ic_star, blue)); background = round(card); pad(6)
                }, FrameLayout.LayoutParams(34.dp, 34.dp, Gravity.TOP or Gravity.END))
            }
        }))
    }
    host.addView(filters(listOf("Suggested", "Favorites", "All"), tab) { tab = it; update() })
    host.flex(scroller(list))
    host.addView(search, LinearLayout.LayoutParams(MATCH, WRAP).apply { setMargins(12.dp, 6.dp, 12.dp, 12.dp) })
    search.doAfterTextChanged { update() }
    update()
}
