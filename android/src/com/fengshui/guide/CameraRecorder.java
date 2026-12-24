package com.fengshui.guide;

import android.content.Context;
import android.hardware.Camera;
import android.media.CamcorderProfile;
import android.media.MediaRecorder;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import android.view.SurfaceHolder;
import android.view.SurfaceView;

import java.io.File;
import java.util.List;

/**
 * Camera preview + MP4 (H.264/AAC) recording with the classic Camera1 + MediaRecorder API.
 * Simple and reliable on Huawei/HarmonyOS devices; we only need rear camera walkthrough clips.
 */
public class CameraRecorder implements SurfaceHolder.Callback {
    private static final String TAG = "FengshuiCamera";

    public interface Callback {
        void onCameraReady();
        void onCameraError(String message);
        void onRecordingStarted();
        /** file == null && error != null means recording failed / too short. */
        void onRecordingStopped(File file, long durationMs, String error);
    }

    private final Context context;
    private final SurfaceView surfaceView;
    private final Callback callback;
    private final Handler main = new Handler(Looper.getMainLooper());

    private Camera camera;
    private int cameraId = -1;
    private int cameraOrientation = 90;
    private int facing = Camera.CameraInfo.CAMERA_FACING_BACK;
    private int displayOrientation = 90;
    private int previewW = 1280, previewH = 720;

    private boolean surfaceReady = false;
    private boolean previewing = false;
    private boolean recording = false;
    private boolean opening = false;
    private boolean released = false;

    private MediaRecorder recorder;
    private File currentFile;
    private long startMs;

    public CameraRecorder(Context ctx, SurfaceView sv, Callback cb) {
        this.context = ctx;
        this.surfaceView = sv;
        this.callback = cb;
        sv.getHolder().addCallback(this);
    }

    @Override
    public void surfaceCreated(SurfaceHolder holder) {
        surfaceReady = true;
        if (camera != null) startPreviewSafe();
        else openCamera();
    }

    @Override
    public void surfaceChanged(SurfaceHolder holder, int format, int width, int height) {
        if (camera != null && !previewing) startPreviewSafe();
    }

    @Override
    public void surfaceDestroyed(SurfaceHolder holder) {
        surfaceReady = false;
    }

    public boolean isReady() {
        return camera != null && previewing && !released;
    }

    public boolean isRecording() {
        return recording;
    }

    private void openCamera() {
        if (opening || camera != null || released) return;
        opening = true;
        new Thread(() -> {
            Camera c = null;
            try {
                Camera.CameraInfo info = new Camera.CameraInfo();
                int chosen = -1;
                for (int i = 0; i < Camera.getNumberOfCameras(); i++) {
                    Camera.getCameraInfo(i, info);
                    if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) {
                        chosen = i;
                        break;
                    }
                }
                if (chosen < 0) chosen = 0;
                Camera.getCameraInfo(chosen, info);
                c = Camera.open(chosen);
                Camera.Parameters p = c.getParameters();
                List<Camera.Size> sizes = p.getSupportedPreviewSizes();
                Camera.Size best = null;
                if (sizes != null) {
                    for (Camera.Size s : sizes) {
                        if (s.width == 1280 && s.height == 720) { best = s; break; }
                    }
                    if (best == null) {
                        for (Camera.Size s : sizes) {
                            if (s.width * 9 == s.height * 16 && s.width <= 1920) {
                                if (best == null || s.width > best.width) best = s;
                            }
                        }
                    }
                    if (best == null) {
                        int target = 1280 * 720;
                        long bestDiff = Long.MAX_VALUE;
                        for (Camera.Size s : sizes) {
                            long diff = Math.abs((long) s.width * s.height - target);
                            if (diff < bestDiff) { bestDiff = diff; best = s; }
                        }
                    }
                }
                if (best != null) p.setPreviewSize(best.width, best.height);
                try {
                    List<String> focus = p.getSupportedFocusModes();
                    if (focus != null && focus.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO)) {
                        p.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO);
                    }
                } catch (Exception ignored) {}
                try {
                    p.setRecordingHint(true);
                } catch (Exception ignored) {}
                c.setParameters(p);
                Camera.Size ps = p.getPreviewSize();
                final int fw = ps.width, fh = ps.height;
                int degrees = 0; // portrait-locked activity
                int result;
                if (info.facing == Camera.CameraInfo.CAMERA_FACING_FRONT) {
                    result = (info.orientation + degrees) % 360;
                    result = (360 - result) % 360;
                } else {
                    result = (info.orientation - degrees + 360) % 360;
                }
                final int orientation = info.orientation;
                final int displayRot = result;
                final int chosenId = chosen;
                final int chosenFacing = info.facing;
                final Camera opened = c;
                main.post(() -> {
                    opening = false;
                    if (released) {
                        try { opened.release(); } catch (Exception ignored) {}
                        return;
                    }
                    camera = opened;
                    cameraId = chosenId;
                    cameraOrientation = orientation;
                    facing = chosenFacing;
                    displayOrientation = displayRot;
                    previewW = fw;
                    previewH = fh;
                    if (surfaceView instanceof AspectSurfaceView) {
                        ((AspectSurfaceView) surfaceView).setAspect((float) fw / (float) fh);
                    }
                    try {
                        camera.setDisplayOrientation(displayRot);
                    } catch (Exception e) {
                        Log.w(TAG, "setDisplayOrientation", e);
                    }
                    startPreviewSafe();
                    callback.onCameraReady();
                });
            } catch (Exception e) {
                Log.e(TAG, "openCamera failed", e);
                if (c != null) {
                    try { c.release(); } catch (Exception ignored) {}
                }
                opening = false;
                final String msg = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
                main.post(() -> {
                    if (!released) callback.onCameraError("相机打开失败：" + msg);
                });
            }
        }, "camera-open").start();
    }

    private void startPreviewSafe() {
        if (camera == null || released || !surfaceReady) return;
        try {
            camera.setPreviewDisplay(surfaceView.getHolder());
            camera.startPreview();
            previewing = true;
        } catch (Exception e) {
            Log.e(TAG, "startPreview failed", e);
        }
    }

    private int recordingOrientation() {
        if (facing == Camera.CameraInfo.CAMERA_FACING_FRONT) {
            return (360 - cameraOrientation) % 360;
        }
        return cameraOrientation;
    }

    public boolean startRecording() {
        if (camera == null || recording || released) return false;
        File dir = new File(context.getExternalFilesDir(null), "recordings");
        if (!dir.exists()) dir.mkdirs();
        currentFile = new File(dir, "walk_" + System.currentTimeMillis() + ".mp4");
        MediaRecorder r = null;
        try {
            camera.unlock();
            r = new MediaRecorder();
            r.setCamera(camera);
            r.setAudioSource(MediaRecorder.AudioSource.CAMCORDER);
            r.setVideoSource(MediaRecorder.VideoSource.CAMERA);
            CamcorderProfile profile;
            if (CamcorderProfile.hasProfile(cameraId, CamcorderProfile.QUALITY_720P)) {
                profile = CamcorderProfile.get(cameraId, CamcorderProfile.QUALITY_720P);
            } else {
                profile = CamcorderProfile.get(cameraId, CamcorderProfile.QUALITY_HIGH);
            }
            profile.videoCodec = MediaRecorder.VideoEncoder.H264;
            profile.audioCodec = MediaRecorder.AudioEncoder.AAC;
            profile.fileFormat = MediaRecorder.OutputFormat.MPEG_4;
            profile.videoBitRate = 3_200_000;
            profile.videoFrameRate = 24;
            profile.audioBitRate = 96_000;
            profile.audioChannels = 1;
            profile.audioSampleRate = 44100;
            r.setProfile(profile);
            r.setOrientationHint(recordingOrientation());
            r.setOutputFile(currentFile.getAbsolutePath());
            if (surfaceReady) r.setPreviewDisplay(surfaceView.getHolder().getSurface());
            r.prepare();
            r.start();
            recorder = r;
            recording = true;
            previewing = false;
            startMs = SystemClock.elapsedRealtime();
            callback.onRecordingStarted();
            return true;
        } catch (Exception e) {
            Log.e(TAG, "startRecording failed", e);
            if (r != null) {
                try { r.reset(); } catch (Exception ignored) {}
                try { r.release(); } catch (Exception ignored) {}
            }
            recorder = null;
            recording = false;
            try { camera.lock(); } catch (Exception ignored) {}
            resumePreview();
            if (currentFile != null && currentFile.exists()) currentFile.delete();
            currentFile = null;
            final String msg = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
            callback.onCameraError("录制启动失败：" + msg);
            return false;
        }
    }

    public void stopRecording() {
        if (!recording || recorder == null) return;
        long duration = SystemClock.elapsedRealtime() - startMs;
        File f = currentFile;
        String err = null;
        try {
            recorder.stop();
        } catch (Exception e) {
            Log.e(TAG, "stop failed", e);
            err = "录制时间太短或被打断";
        }
        recording = false;
        cleanupRecorder();
        try { camera.lock(); } catch (Exception ignored) {}
        resumePreview();
        currentFile = null;
        if (err != null || f == null || !f.exists() || f.length() < 30_000) {
            if (f != null) f.delete();
            callback.onRecordingStopped(null, duration, err != null ? err : "录得太短了，至少拍几秒钟");
            return;
        }
        callback.onRecordingStopped(f, duration, null);
    }

    private void cleanupRecorder() {
        if (recorder != null) {
            try { recorder.reset(); } catch (Exception ignored) {}
            try { recorder.release(); } catch (Exception ignored) {}
            recorder = null;
        }
    }

    private void resumePreview() {
        if (camera == null || released) return;
        try {
            camera.reconnect();
        } catch (Exception ignored) {}
        try {
            camera.setPreviewDisplay(surfaceView.getHolder());
        } catch (Exception ignored) {}
        try {
            camera.startPreview();
            previewing = true;
        } catch (Exception e) {
            Log.w(TAG, "resumePreview failed", e);
        }
    }

    public void release() {
        if (released) return;
        released = true;
        if (recording && recorder != null) {
            try { recorder.stop(); } catch (Exception ignored) {}
            recording = false;
            if (currentFile != null && currentFile.exists()) currentFile.delete();
        }
        cleanupRecorder();
        Camera c = camera;
        camera = null;
        previewing = false;
        if (c != null) {
            try { c.setPreviewCallback(null); } catch (Exception ignored) {}
            try { c.stopPreview(); } catch (Exception ignored) {}
            try { c.release(); } catch (Exception ignored) {}
        }
    }
}
