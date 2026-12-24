package com.fengshui.guide;

import android.content.Context;
import android.util.AttributeSet;
import android.view.SurfaceView;

/** SurfaceView that keeps a portrait aspect ratio (height = width * aspect) inside a FrameLayout. */
public class AspectSurfaceView extends SurfaceView {
    private float aspect = 16f / 9f; // height / width in portrait

    public AspectSurfaceView(Context context) {
        super(context);
    }

    public AspectSurfaceView(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    public void setAspect(float portraitHeightOverWidth) {
        if (portraitHeightOverWidth > 0.3f && portraitHeightOverWidth < 3f) {
            aspect = portraitHeightOverWidth;
            requestLayout();
        }
    }

    @Override
    protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
        int w = MeasureSpec.getSize(widthMeasureSpec);
        if (w == 0) w = getResources().getDisplayMetrics().widthPixels;
        int h = Math.round(w * aspect);
        setMeasuredDimension(w, h);
    }
}
