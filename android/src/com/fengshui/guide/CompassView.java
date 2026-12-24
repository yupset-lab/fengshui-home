package com.fengshui.guide;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.view.View;

/** Decorative compass rose for the home screen (not a sensor). */
public class CompassView extends View {
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private String[] labels = {"北", "东北", "东", "东南", "南", "西南", "西", "西北"};

    public CompassView(Context c) {
        super(c);
        paint.setTypeface(Typeface.create("serif", Typeface.BOLD));
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        int w = getWidth(), h = getHeight();
        float cx = w / 2f, cy = h / 2f;
        float R = Math.min(w, h) * 0.46f;

        // soft radial glow
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(0x14D8B26A);
        canvas.drawCircle(cx, cy, R * 1.08f, paint);

        // outer rings
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(dp(1.4f));
        paint.setColor(0x88D8B26A);
        canvas.drawCircle(cx, cy, R, paint);
        paint.setStrokeWidth(dp(1f));
        paint.setColor(0x40D8B26A);
        canvas.drawCircle(cx, cy, R * 0.82f, paint);
        canvas.drawCircle(cx, cy, R * 0.45f, paint);

        // 24 ticks
        for (int i = 0; i < 24; i++) {
            float a = (float) Math.toRadians(i * 15 - 90);
            boolean major = i % 3 == 0;
            float r1 = R * (major ? 0.88f : 0.92f);
            float r2 = R;
            paint.setStrokeWidth(dp(major ? 1.6f : 1f));
            paint.setColor(major ? 0xCCD8B26A : 0x66D8B26A);
            canvas.drawLine(cx + (float) Math.cos(a) * r1, cy + (float) Math.sin(a) * r1,
                    cx + (float) Math.cos(a) * r2, cy + (float) Math.sin(a) * r2, paint);
        }

        // eight directions text
        paint.setStyle(Paint.Style.FILL);
        paint.setTextAlign(Paint.Align.CENTER);
        int[] colors = {0xFFE8674B, 0xFFBFA97E, 0xFFE8DCC4, 0xFFBFA97E, 0xFFE8DCC4, 0xFFBFA97E, 0xFFE8DCC4, 0xFFBFA97E};
        for (int i = 0; i < 8; i++) {
            double a = Math.toRadians(i * 45 - 90);
            float r = R * 0.67f;
            float x = cx + (float) Math.cos(a) * r;
            float y = cy + (float) Math.sin(a) * r;
            paint.setColor(colors[i]);
            paint.setTextSize(dp(i % 2 == 0 ? 14f : 10.5f));
            paint.setTypeface(Typeface.create("serif", i % 2 == 0 ? Typeface.BOLD : Typeface.NORMAL));
            float tw = paint.measureText(labels[i]);
            canvas.drawText(labels[i], x, y + dp(i % 2 == 0 ? 5f : 4f) - 0, paint);
        }

        // needle: north = vermilion, south = muted gold
        Path north = new Path();
        north.moveTo(cx, cy - R * 0.56f);
        north.lineTo(cx + R * 0.075f, cy);
        north.lineTo(cx - R * 0.075f, cy);
        north.close();
        paint.setColor(0xFFE8674B);
        canvas.drawPath(north, paint);

        Path south = new Path();
        south.moveTo(cx, cy + R * 0.56f);
        south.lineTo(cx + R * 0.075f, cy);
        south.lineTo(cx - R * 0.075f, cy);
        south.close();
        paint.setColor(0x99D8B26A);
        canvas.drawPath(south, paint);

        // center hub
        paint.setColor(0xFF101613);
        canvas.drawCircle(cx, cy, dp(6f), paint);
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(dp(1.6f));
        paint.setColor(0xFFD8B26A);
        canvas.drawCircle(cx, cy, dp(6f), paint);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(0xFFE8674B);
        canvas.drawCircle(cx, cy, dp(2.2f), paint);

        // little brass arcs on left/right for a compass feel
        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(dp(2f));
        paint.setColor(0x99D8B26A);
        RectF arc = new RectF(cx - R * 0.3f, cy - R * 0.3f, cx + R * 0.3f, cy + R * 0.3f);
        canvas.drawArc(arc, 200, 50, false, paint);
        canvas.drawArc(arc, 20, 50, false, paint);
    }

    private float dp(float v) {
        return Ui.dp(getContext(), v);
    }
}
