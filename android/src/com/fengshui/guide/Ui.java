package com.fengshui.guide;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Small UI helpers — keeps the app free of AndroidX dependencies. */
final class Ui {
    static final int BG = 0xFF101613;
    static final int BG2 = 0xFF17211B;
    static final int CARD = 0xFF1B2620;
    static final int LINE = 0xFF2C3A32;
    static final int TEXT = 0xFFF4EDE0;
    static final int TEXT2 = 0xFFAFA694;
    static final int GOLD = 0xFFD8B26A;
    static final int RED = 0xFFD4553A;
    static final int RED_DEEP = 0xFFB8432A;
    static final int JADE = 0xFF83B79A;
    static final int PAPER = 0xFFF6EFE2;

    private Ui() {}

    static int dp(Context c, float v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, c.getResources().getDisplayMetrics()));
    }

    static TextView tv(Context c, String text, float sp, int color, boolean serif, boolean bold) {
        TextView t = new TextView(c);
        t.setText(text);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        t.setIncludeFontPadding(false);
        setFont(t, serif, bold);
        return t;
    }

    static void setFont(TextView tv, boolean serif, boolean bold) {
        if (serif) {
            tv.setTypeface(Typeface.create("serif", bold ? Typeface.BOLD : Typeface.NORMAL));
        } else if (bold) {
            tv.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        } else {
            tv.setTypeface(Typeface.create("sans-serif", Typeface.NORMAL));
        }
    }

    static GradientDrawable round(int fill, float radiusPx, int strokeColor, int strokeWidthPx) {
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.RECTANGLE);
        g.setColor(fill);
        g.setCornerRadius(radiusPx);
        if (strokeWidthPx > 0) g.setStroke(strokeWidthPx, strokeColor);
        return g;
    }

    static GradientDrawable circle(int fill, int strokeColor, int strokeWidthPx) {
        GradientDrawable g = new GradientDrawable();
        g.setShape(GradientDrawable.OVAL);
        g.setColor(fill);
        if (strokeWidthPx > 0) g.setStroke(strokeWidthPx, strokeColor);
        return g;
    }

    static GradientDrawable vgrad(int top, int bottom, float radiusPx) {
        GradientDrawable g = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[]{top, bottom});
        g.setShape(GradientDrawable.RECTANGLE);
        g.setCornerRadius(radiusPx);
        return g;
    }

    static RippleDrawable ripple(int fill, float radiusPx, int rippleColor) {
        return new RippleDrawable(ColorStateList.valueOf(rippleColor), round(fill, radiusPx, 0, 0), null);
    }

    static RippleDrawable rippleStroke(int fill, float radiusPx, int strokeColor, int strokeW, int rippleColor) {
        return new RippleDrawable(ColorStateList.valueOf(rippleColor), round(fill, radiusPx, strokeColor, strokeW), null);
    }

    static LinearLayout.LayoutParams lp(int w, int h) {
        return new LinearLayout.LayoutParams(w, h);
    }

    static LinearLayout.LayoutParams lpm(int w, int h, float weight) {
        return new LinearLayout.LayoutParams(w, h, weight);
    }

    static View spacer(Context c, int h) {
        View v = new View(c);
        v.setLayoutParams(new LinearLayout.LayoutParams(1, dp(c, h)));
        return v;
    }

    static TextView pillButton(Context c, String text, int bgColor, int textColor, float heightDp, float radiusDp) {
        TextView b = tv(c, text, 16, textColor, false, true);
        b.setGravity(Gravity.CENTER);
        b.setBackground(ripple(bgColor, dp(c, radiusDp), 0x55FFFFFF));
        b.setLayoutParams(new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(c, heightDp)));
        b.setClickable(true);
        b.setFocusable(true);
        return b;
    }
}
