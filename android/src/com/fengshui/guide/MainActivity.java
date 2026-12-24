package com.fengshui.guide;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.InputType;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.animation.AlphaAnimation;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.ArrayAdapter;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;
import android.widget.VideoView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

public class MainActivity extends Activity {
    private static final int REQ_PERMS = 1001;
    private static final String[] HINTS = {
            "先环顾四周：现在是哪个房间？",
            "窗朝哪个方向？采光怎么样？",
            "说说家具：床、沙发、灶台、镜子都在哪？",
            "注意头顶和脚下：横梁、尖角、杂物、防滑。",
            "慢慢走，别着急，想到什么说什么。",
            "这是哪里？哪里是南？看到什么说什么。"
    };
    // report styles
    static final String STYLE_MODERN = "modern", STYLE_BAZHAI = "bazhai", STYLE_FEIXING = "feixing";
    static final String[] BAZHAI_CODES = {"N", "NE", "E", "SE", "S", "SW", "W", "NW"};
    static final String[] BAZHAI_LABELS = {
            "坐北朝南（坎宅 · 东四宅）", "坐东北朝西南（艮宅 · 西四宅）", "坐东朝西（震宅 · 东四宅）",
            "坐东南朝西北（巽宅 · 东四宅）", "坐南朝北（离宅 · 东四宅）", "坐西南朝东北（坤宅 · 西四宅）",
            "坐西朝东（兑宅 · 西四宅）", "坐西北朝东南（乾宅 · 西四宅）"
    };
    static final String[] FEIXING_CODES = {
            "ren", "zi", "gui", "chou", "gen", "yin", "jia", "mao", "yi", "chen", "xun", "si",
            "bing", "wu", "ding", "wei", "kun", "shen", "geng", "you", "xin", "xu", "qian", "hai"
    };
    static final String[] FEIXING_LABELS = {
            "壬山丙向（坐北偏西）", "子山午向（坐正北）", "癸山丁向（坐北偏东）", "丑山未向（坐东北偏北）",
            "艮山坤向（坐东北）", "寅山申向（坐东北偏东）", "甲山庚向（坐东偏北）", "卯山酉向（坐正东）",
            "乙山辛向（坐东偏南）", "辰山戌向（坐东南偏东）", "巽山乾向（坐东南）", "巳山亥向（坐东南偏南）",
            "丙山壬向（坐南偏东）", "午山子向（坐正南）", "丁山癸向（坐南偏西）", "未山丑向（坐西南偏南）",
            "坤山艮向（坐西南）", "申山寅向（坐西南偏西）", "庚山甲向（坐西偏南）", "酉山卯向（坐正西）",
            "辛山乙向（坐西偏北）", "戌山辰向（坐西北偏西）", "乾山巽向（坐西北）", "亥山巳向（坐西北偏北）"
    };
    static final int[] FEIXING_PERIODS = {9, 8, 7, 6, 5, 4, 3, 2, 1};
    static final String[] FEIXING_PERIOD_LABELS = {
            "九运（2024–2043）", "八运（2004–2023）", "七运（1984–2003）", "六运（1964–1983）",
            "五运（1944–1963）", "四运（1924–1943）", "三运（1904–1923）", "二运（1884–1903）", "一运（1864–1883）"
    };

    // selected report style (kept while the app is alive)
    private String selectedStyle = STYLE_MODERN;
    private String bazhaiSitting = "";
    private String feixingSitting = "";
    private int feixingPeriod = 0;
    private TextView styleSummaryTv;

    private FrameLayout root;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private String screen = "home";
    private int generation = 0;

    // record screen
    private CameraRecorder cameraRecorder;
    private AspectSurfaceView surfaceView;
    private boolean cameraReady = false;
    private boolean isRecording = false;
    private long recordStartMs = 0;
    private TextView timerTv;
    private TextView hintTv;
    private TextView recLabelTv;
    private TextView recTipTv;
    private View recInner;
    private View recButton;
    private Runnable timerTask;
    private Runnable hintTask;
    private int hintIdx = 0;

    // review / upload
    private File recordedFile;
    private long recordedDurationMs = 0;
    private boolean uploading = false;
    private LinearLayout reviewButtons;
    private TextView primaryBtn;
    private LinearLayout uploadCard;
    private TextView uploadStateTv;
    private TextView uploadDetailTv;
    private ProgressBar uploadProgress;

    // report
    private WebView webView;
    private ProgressBar webProgress;
    private TextView reportErrorTv;
    private String reportBase;
    private String reportJobId;

    // home
    private TextView settingsLabel;

    // ------------------------------------------------------------ lifecycle
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(Ui.BG);
        getWindow().setNavigationBarColor(Ui.BG);
        root = new FrameLayout(this);
        root.setBackgroundColor(Ui.BG);
        setContentView(root);
        showHome();
        // First launch on a fresh install: ask for the analysis server address.
        SharedPreferences sp = getSharedPreferences(ApiClient.PREFS, MODE_PRIVATE);
        if (!sp.contains(ApiClient.KEY_URL)) {
            ui.postDelayed(this::showSettingsDialog, 450);
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        if ("record".equals(screen) && isRecording) {
            stopRecordingAndReview();
        }
    }

    @Override
    protected void onDestroy() {
        generation++;
        stopTimers();
        releaseCamera();
        if (webView != null) {
            try {
                webView.stopLoading();
                webView.destroy();
            } catch (Exception ignored) {}
            webView = null;
        }
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if ("record".equals(screen)) {
            if (isRecording) stopRecordingAndReview();
            else showHome();
            return;
        }
        if ("review".equals(screen)) {
            if (uploading) Toast.makeText(this, "正在生成报告，请稍候…", Toast.LENGTH_SHORT).show();
            else showHome();
            return;
        }
        if ("report".equals(screen) || "history".equals(screen)) {
            showHome();
            return;
        }
        if ("restyle".equals(screen)) {
            showReport(reportBase, reportJobId);
            return;
        }
        super.onBackPressed();
    }

    // ------------------------------------------------------------ helpers
    private int dp(float v) {
        return Ui.dp(this, v);
    }

    private void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_SHORT).show();
    }

    private void releaseCamera() {
        if (cameraRecorder != null) {
            cameraRecorder.release();
            cameraRecorder = null;
        }
        cameraReady = false;
        isRecording = false;
    }

    private void stopTimers() {
        if (timerTask != null) {
            ui.removeCallbacks(timerTask);
            timerTask = null;
        }
        if (hintTask != null) {
            ui.removeCallbacks(hintTask);
            hintTask = null;
        }
    }

    private void clearKeepScreenOn() {
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    private void discardRecordedFile() {
        File f = recordedFile;
        recordedFile = null;
        if (f != null) {
            try {
                if (f.exists()) f.delete();
            } catch (Exception ignored) {}
        }
    }

    private boolean hasPermissions() {
        return checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
                && checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
    }

    private void onStartTap() {
        if (!hasPermissions()) {
            requestPermissions(new String[]{Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO}, REQ_PERMS);
            return;
        }
        showRecordScreen();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode != REQ_PERMS) return;
        boolean all = grantResults.length >= 2;
        for (int r : grantResults) if (r != PackageManager.PERMISSION_GRANTED) all = false;
        if (all) {
            showRecordScreen();
        } else {
            new AlertDialog.Builder(this)
                    .setTitle("需要相机和麦克风")
                    .setMessage("看宅需要用到相机拍画面、麦克风录下你的解说。请到系统设置里允许这两项权限。")
                    .setPositiveButton("去设置", (d, w) -> {
                        try {
                            Intent i = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName()));
                            startActivity(i);
                        } catch (Exception ignored) {}
                    })
                    .setNegativeButton("算了", null)
                    .show();
        }
    }

    private TextView circleTextBtn(String glyph, float sp) {
        TextView b = Ui.tv(this, glyph, sp, Ui.TEXT, false, false);
        b.setGravity(Gravity.CENTER);
        b.setBackground(Ui.rippleStroke(0x88000000, dp(99), 0x33FFFFFF, 1, 0x44FFFFFF));
        b.setClickable(true);
        b.setFocusable(true);
        return b;
    }

    private TextView ghostChip(String text) {
        TextView t = Ui.tv(this, text, 12.5f, Ui.TEXT, false, true);
        t.setPadding(dp(14), dp(9), dp(14), dp(9));
        t.setBackground(Ui.rippleStroke(0x00000000, dp(99), Ui.LINE, 1, 0x33FFFFFF));
        t.setClickable(true);
        t.setFocusable(true);
        return t;
    }

    // ------------------------------------------------------------ HOME
    private void showHome() {
        generation++;
        stopTimers();
        releaseCamera();
        clearKeepScreenOn();
        discardRecordedFile();
        screen = "home";
        root.removeAllViews();
        root.setBackgroundColor(Ui.BG);

        ScrollView sv = new ScrollView(this);
        sv.setFillViewport(true);
        sv.setOverScrollMode(View.OVER_SCROLL_NEVER);
        root.addView(sv, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(24), dp(30), dp(24), dp(26));
        sv.addView(col, new ScrollView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // top bar
        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        View dot = new View(this);
        dot.setBackground(Ui.circle(Ui.RED, 0, 0));
        LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(dp(7), dp(7));
        dlp.rightMargin = dp(8);
        top.addView(dot, dlp);
        TextView brand = Ui.tv(this, "AI 陪你看宅", 12f, Ui.GOLD, false, true);
        brand.setLetterSpacing(0.2f);
        top.addView(brand);
        top.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1f));
        TextView settingsBtn = Ui.tv(this, "服务器设置", 12.5f, Ui.TEXT2, false, true);
        settingsBtn.setPadding(dp(14), dp(7), dp(14), dp(7));
        settingsBtn.setBackground(Ui.rippleStroke(0x00000000, dp(99), Ui.LINE, 1, 0x33FFFFFF));
        settingsBtn.setOnClickListener(v -> showSettingsDialog());
        top.addView(settingsBtn);
        col.addView(top);

        // compass
        CompassView compass = new CompassView(this);
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(dp(204), dp(204));
        clp.gravity = Gravity.CENTER_HORIZONTAL;
        clp.topMargin = dp(14);
        col.addView(compass, clp);

        TextView title = Ui.tv(this, "走一走，说一说\n让 AI 陪你看懂这个家", 29f, Ui.TEXT, true, true);
        title.setGravity(Gravity.CENTER);
        title.setLineSpacing(dp(6), 1f);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        tlp.gravity = Gravity.CENTER_HORIZONTAL;
        tlp.topMargin = dp(12);
        col.addView(title, tlp);

        TextView sub = Ui.tv(this, "现代派 · 八宅 · 玄空飞星\n给家里做一次有温度的环境体检", 13.5f, Ui.TEXT2, false, false);
        sub.setGravity(Gravity.CENTER);
        sub.setLineSpacing(dp(5), 1f);
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        slp.gravity = Gravity.CENTER_HORIZONTAL;
        slp.topMargin = dp(12);
        col.addView(sub, slp);

        // how-to card
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(Ui.round(Ui.CARD, dp(18), Ui.LINE, 1));
        card.setPadding(dp(18), dp(15), dp(18), dp(15));
        LinearLayout.LayoutParams cardLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        cardLp.topMargin = dp(22);
        col.addView(card, cardLp);

        LinearLayout cardHead = new LinearLayout(this);
        cardHead.setGravity(Gravity.CENTER_VERTICAL);
        TextView how = Ui.tv(this, "怎么拍", 13f, Ui.GOLD, false, true);
        how.setLetterSpacing(0.12f);
        cardHead.addView(how);
        cardHead.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1f));
        cardHead.addView(Ui.tv(this, "约 2–5 分钟", 12f, Ui.TEXT2, false, false));
        card.addView(cardHead);

        String[][] steps = {
                {"1", "慢慢走，镜头朝前", "像给家里打视频电话一样，边走边看"},
                {"2", "说清是哪儿、朝哪儿", "“这是朝南的客厅”“这是西南角的楼梯”"},
                {"3", "看到什么说什么", "窗、床、灶、镜、横梁、杂物……都可以说"}
        };
        for (String[] st : steps) {
            LinearLayout row = new LinearLayout(this);
            row.setGravity(Gravity.TOP);
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            rlp.topMargin = dp(12);
            card.addView(row, rlp);

            TextView num = Ui.tv(this, st[0], 11.5f, Ui.GOLD, false, true);
            num.setGravity(Gravity.CENTER);
            num.setBackground(Ui.circle(0x26D8B26A, 0x55D8B26A, 1));
            LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(dp(22), dp(22));
            nlp.topMargin = dp(1);
            nlp.rightMargin = dp(11);
            row.addView(num, nlp);

            LinearLayout texts = new LinearLayout(this);
            texts.setOrientation(LinearLayout.VERTICAL);
            row.addView(texts, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
            texts.addView(Ui.tv(this, st[1], 14.5f, Ui.TEXT, false, true));
            TextView d = Ui.tv(this, st[2], 12.5f, Ui.TEXT2, false, false);
            LinearLayout.LayoutParams dlp2 = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            dlp2.topMargin = dp(3);
            texts.addView(d, dlp2);
        }

        // start button
        TextView start = Ui.pillButton(this, "开始看宅", Ui.RED_DEEP, 0xFFFFF6E8, 58, 29);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(58));
        blp.topMargin = dp(20);
        col.addView(start, blp);
        start.setOnClickListener(v -> onStartTap());

        // secondary row
        LinearLayout row2 = new LinearLayout(this);
        row2.setGravity(Gravity.CENTER_HORIZONTAL);
        LinearLayout.LayoutParams r2lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        r2lp.topMargin = dp(12);
        col.addView(row2, r2lp);

        TextView hist = ghostChip("看宅记录");
        hist.setOnClickListener(v -> showHistory());
        row2.addView(hist);

        settingsLabel = ghostChip("服务器 " + ApiClient.hostLabel(this));
        LinearLayout.LayoutParams shlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        shlp.leftMargin = dp(10);
        row2.addView(settingsLabel, shlp);
        settingsLabel.setOnClickListener(v -> showSettingsDialog());

        // footer
        TextView foot = Ui.tv(this, "视频与语音只保存在你的电脑上 · 初版 " + ApiClient.VERSION, 11f, 0xFF7E776A, false, false);
        foot.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams flp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        flp.topMargin = dp(20);
        col.addView(foot, flp);
    }

    // ------------------------------------------------------------ RECORD
    private void showRecordScreen() {
        if (!hasPermissions()) {
            requestPermissions(new String[]{Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO}, REQ_PERMS);
            return;
        }
        generation++;
        stopTimers();
        releaseCamera();
        clearKeepScreenOn();
        discardRecordedFile();
        screen = "record";
        isRecording = false;
        cameraReady = false;
        hintIdx = 0;

        root.removeAllViews();
        root.setBackgroundColor(Color.BLACK);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(Color.BLACK);
        root.addView(frame, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        surfaceView = new AspectSurfaceView(this);
        FrameLayout.LayoutParams svlp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        svlp.gravity = Gravity.CENTER_HORIZONTAL | Gravity.CENTER_VERTICAL;
        frame.addView(surfaceView, svlp);

        // top overlay
        LinearLayout topCol = new LinearLayout(this);
        topCol.setOrientation(LinearLayout.VERTICAL);
        topCol.setPadding(dp(16), dp(16), dp(16), 0);

        LinearLayout topBar = new LinearLayout(this);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        TextView back = circleTextBtn("‹", 24f);
        back.setOnClickListener(v -> onBackPressed());
        topBar.addView(back, new LinearLayout.LayoutParams(dp(42), dp(42)));

        FrameLayout timerWrap = new FrameLayout(this);
        timerTv = Ui.tv(this, "准备中…", 14f, Ui.TEXT, false, true);
        timerTv.setGravity(Gravity.CENTER);
        timerTv.setPadding(dp(14), dp(6), dp(14), dp(6));
        timerTv.setBackground(Ui.round(0x99000000, dp(99), 0, 0));
        FrameLayout.LayoutParams twlp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        twlp.gravity = Gravity.CENTER;
        timerWrap.addView(timerTv, twlp);
        topBar.addView(timerWrap, new LinearLayout.LayoutParams(0, dp(42), 1f));

        View rightSpacer = new View(this);
        topBar.addView(rightSpacer, new LinearLayout.LayoutParams(dp(42), dp(42)));
        topCol.addView(topBar);

        hintTv = Ui.tv(this, "慢慢走 · 对准房间 · 看到什么说什么", 13f, Ui.TEXT, false, false);
        hintTv.setGravity(Gravity.CENTER);
        hintTv.setPadding(dp(14), dp(7), dp(14), dp(7));
        hintTv.setBackground(Ui.round(0x8C000000, dp(99), 0, 0));
        hintTv.setMaxWidth(dp(340));
        LinearLayout.LayoutParams hlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hlp.gravity = Gravity.CENTER_HORIZONTAL;
        hlp.topMargin = dp(12);
        topCol.addView(hintTv, hlp);
        frame.addView(topCol, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        // bottom overlay
        LinearLayout bottom = new LinearLayout(this);
        bottom.setOrientation(LinearLayout.VERTICAL);
        bottom.setGravity(Gravity.CENTER_HORIZONTAL);

        FrameLayout btn = new FrameLayout(this);
        View ring = new View(this);
        ring.setBackground(Ui.circle(0x00000000, 0xCCD8B26A, dp(2)));
        FrameLayout.LayoutParams rlp = new FrameLayout.LayoutParams(dp(88), dp(88));
        rlp.gravity = Gravity.CENTER;
        btn.addView(ring, rlp);
        recInner = new View(this);
        FrameLayout.LayoutParams ilp = new FrameLayout.LayoutParams(dp(62), dp(62));
        ilp.gravity = Gravity.CENTER;
        recInner.setBackground(Ui.circle(Ui.RED, 0, 0));
        btn.addView(recInner, ilp);
        btn.setAlpha(0.5f);
        btn.setClickable(true);
        btn.setOnClickListener(v -> onRecordTap());
        bottom.addView(btn, new LinearLayout.LayoutParams(dp(96), dp(96)));
        recButton = btn;

        recLabelTv = Ui.tv(this, "相机准备中…", 14f, Ui.TEXT, false, true);
        recLabelTv.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams rllp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rllp.topMargin = dp(10);
        bottom.addView(recLabelTv, rllp);

        recTipTv = Ui.tv(this, "边走边说 · 想到什么说什么", 12f, Ui.TEXT2, false, false);
        recTipTv.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams rtlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rtlp.topMargin = dp(5);
        bottom.addView(recTipTv, rtlp);

        FrameLayout.LayoutParams blp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        blp.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
        blp.bottomMargin = dp(36);
        frame.addView(bottom, blp);

        cameraRecorder = new CameraRecorder(this, surfaceView, new CameraRecorder.Callback() {
            @Override
            public void onCameraReady() {
                runOnUiThread(() -> {
                    if (!"record".equals(screen)) return;
                    cameraReady = true;
                    if (recButton != null) recButton.setAlpha(1f);
                    if (!isRecording) {
                        if (recLabelTv != null) recLabelTv.setText("轻点开始 · 边走边说");
                        if (timerTv != null) timerTv.setText("00:00");
                    }
                });
            }

            @Override
            public void onCameraError(String message) {
                runOnUiThread(() -> {
                    if (!"record".equals(screen)) return;
                    if (recLabelTv != null) recLabelTv.setText("相机出了点问题");
                    toast(message);
                });
            }

            @Override
            public void onRecordingStarted() {
                // handled by onRecordTap once startRecording returns true
            }

            @Override
            public void onRecordingStopped(File file, long durationMs, String error) {
                runOnUiThread(() -> {
                    if (file == null) {
                        if ("record".equals(screen)) {
                            isRecording = false;
                            applyRecordingUi(false);
                            if (recLabelTv != null) recLabelTv.setText(cameraReady ? "轻点开始 · 边走边说" : "相机准备中…");
                            if (timerTv != null) timerTv.setText("00:00");
                        }
                        toast(error != null ? error : "录制没有成功，请再试一次");
                        return;
                    }
                    isRecording = false;
                    recordedFile = file;
                    recordedDurationMs = durationMs;
                    showReview(file, durationMs);
                });
            }
        });
    }

    private void applyRecordingUi(boolean rec) {
        if (recInner != null) {
            FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(dp(rec ? 30 : 62), dp(rec ? 30 : 62));
            lp.gravity = Gravity.CENTER;
            recInner.setLayoutParams(lp);
            recInner.setBackground(rec ? Ui.round(0xFFF4EDE0, dp(7), 0, 0) : Ui.circle(Ui.RED, 0, 0));
        }
        if (recLabelTv != null) recLabelTv.setText(rec ? "正在录制 · 再点一下结束" : "轻点开始 · 边走边说");
    }

    private void onRecordTap() {
        if (!"record".equals(screen)) return;
        if (isRecording) {
            stopRecordingAndReview();
            return;
        }
        if (cameraRecorder == null || !cameraReady) {
            toast("相机还在准备，请稍等一下");
            return;
        }
        boolean ok = cameraRecorder.startRecording();
        if (!ok) return;
        isRecording = true;
        recordStartMs = SystemClock.elapsedRealtime();
        applyRecordingUi(true);
        startRecordingTimers();
    }

    private void stopRecordingAndReview() {
        if (!isRecording || cameraRecorder == null) return;
        stopTimers();
        if (recLabelTv != null) recLabelTv.setText("正在保存…");
        cameraRecorder.stopRecording();
    }

    private void startRecordingTimers() {
        stopTimers();
        hintIdx = 0;
        if (hintTv != null) hintTv.setText(HINTS[0]);
        timerTask = new Runnable() {
            @Override
            public void run() {
                if (!isRecording || timerTv == null) return;
                long s = (SystemClock.elapsedRealtime() - recordStartMs) / 1000;
                timerTv.setText(String.format(Locale.US, "● %02d:%02d", s / 60, s % 60));
                ui.postDelayed(this, 500);
            }
        };
        ui.post(timerTask);
        hintTask = new Runnable() {
            @Override
            public void run() {
                if (!isRecording || hintTv == null) return;
                hintIdx = (hintIdx + 1) % HINTS.length;
                hintTv.animate().alpha(0f).setDuration(180).withEndAction(() -> {
                    if (hintTv == null) return;
                    hintTv.setText(HINTS[hintIdx]);
                    hintTv.animate().alpha(1f).setDuration(260).start();
                }).start();
                ui.postDelayed(this, 16000);
            }
        };
        ui.postDelayed(hintTask, 16000);
    }

    // ------------------------------------------------------------ REVIEW
    private void showReview(File file, long durationMs) {
        generation++;
        stopTimers();
        releaseCamera();
        clearKeepScreenOn();
        screen = "review";
        uploading = false;

        root.removeAllViews();
        root.setBackgroundColor(Ui.BG);

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(16), dp(12), dp(16), dp(20));
        root.addView(col, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // top bar
        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView back = circleTextBtn("‹", 24f);
        back.setOnClickListener(v -> onBackPressed());
        top.addView(back, new LinearLayout.LayoutParams(dp(40), dp(40)));
        TextView title = Ui.tv(this, "刚才的走拍", 17f, Ui.TEXT, false, true);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        tlp.leftMargin = dp(10);
        top.addView(title, tlp);
        top.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1f));
        TextView retakeTop = Ui.tv(this, "重拍", 13.5f, Ui.GOLD, false, true);
        retakeTop.setPadding(dp(10), dp(8), dp(4), dp(8));
        retakeTop.setOnClickListener(v -> showRecordScreen());
        top.addView(retakeTop);
        col.addView(top);

        // video box
        FrameLayout videoBox = new FrameLayout(this);
        videoBox.setBackground(Ui.round(0xFF050806, dp(18), Ui.LINE, 1));
        LinearLayout.LayoutParams vlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
        vlp.topMargin = dp(12);
        vlp.bottomMargin = dp(12);
        col.addView(videoBox, vlp);

        final VideoView vv = new VideoView(this);
        FrameLayout.LayoutParams vvlp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT);
        vvlp.gravity = Gravity.CENTER;
        videoBox.addView(vv, vvlp);

        final TextView playBtn = Ui.tv(this, "▶", 26f, Ui.TEXT, false, false);
        playBtn.setGravity(Gravity.CENTER);
        playBtn.setBackground(Ui.circle(0x99000000, 0, 0));
        FrameLayout.LayoutParams plp = new FrameLayout.LayoutParams(dp(64), dp(64));
        plp.gravity = Gravity.CENTER;
        videoBox.addView(playBtn, plp);

        TextView durChip = Ui.tv(this, mmss(durationMs), 12f, Ui.TEXT, false, true);
        durChip.setPadding(dp(8), dp(3), dp(8), dp(3));
        durChip.setBackground(Ui.round(0x99000000, dp(8), 0, 0));
        FrameLayout.LayoutParams dclp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        dclp.gravity = Gravity.BOTTOM | Gravity.START;
        dclp.leftMargin = dp(12);
        dclp.bottomMargin = dp(12);
        videoBox.addView(durChip, dclp);

        final boolean[] playing = {false};
        final View.OnClickListener togglePlay = v -> {
            if (playing[0]) {
                vv.pause();
                playing[0] = false;
                playBtn.setText("▶");
                playBtn.setVisibility(View.VISIBLE);
            } else {
                vv.start();
                playing[0] = true;
                playBtn.setVisibility(View.GONE);
            }
        };
        playBtn.setOnClickListener(togglePlay);
        vv.setOnClickListener(togglePlay);
        videoBox.setOnClickListener(togglePlay);
        vv.setOnPreparedListener(mp -> {
            mp.setLooping(true);
            vv.start();
            playing[0] = true;
            playBtn.setVisibility(View.GONE);
        });
        vv.setOnErrorListener((mp, what, extra) -> {
            playBtn.setVisibility(View.VISIBLE);
            playBtn.setText("▶");
            return true;
        });
        vv.setOnCompletionListener(mp -> {
            playing[0] = false;
            playBtn.setText("▶");
            playBtn.setVisibility(View.VISIBLE);
        });
        vv.setVideoURI(Uri.fromFile(file));

        // info
        TextView tip = Ui.tv(this, "AI 会听你的语音解说，也会看画面里的门窗、家具和格局。", 13f, Ui.TEXT2, false, false);
        tip.setLineSpacing(dp(3), 1f);
        col.addView(tip);
        TextView meta = Ui.tv(this, String.format(Locale.US, "时长 %s · %.1f MB · 视频只保存在你的电脑上", mmss(durationMs), file.length() / 1048576.0), 12f, 0xFF8B8375, false, false);
        LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        mlp.topMargin = dp(4);
        col.addView(meta, mlp);

        // report style row (tap to change)
        LinearLayout styleRow = new LinearLayout(this);
        styleRow.setOrientation(LinearLayout.HORIZONTAL);
        styleRow.setGravity(Gravity.CENTER_VERTICAL);
        styleRow.setBackground(Ui.rippleStroke(Ui.CARD, dp(12), Ui.LINE, 1, 0x22FFFFFF));
        styleRow.setPadding(dp(14), dp(9), dp(10), dp(9));
        styleRow.setClickable(true);
        styleRow.setFocusable(true);
        LinearLayout.LayoutParams srllp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        srllp.topMargin = dp(10);
        col.addView(styleRow, srllp);

        LinearLayout styleTextCol = new LinearLayout(this);
        styleTextCol.setOrientation(LinearLayout.VERTICAL);
        styleRow.addView(styleTextCol, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView styleLab = Ui.tv(this, "报告风格", 10.5f, Ui.TEXT2, false, false);
        styleLab.setLetterSpacing(0.08f);
        styleTextCol.addView(styleLab);
        styleSummaryTv = Ui.tv(this, styleSummaryText(), 14f, Ui.TEXT, false, true);
        styleSummaryTv.setSingleLine(true);
        styleSummaryTv.setEllipsize(TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams sstlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sstlp.topMargin = dp(2);
        styleTextCol.addView(styleSummaryTv, sstlp);
        TextView change = Ui.tv(this, "更换 ›", 13f, Ui.GOLD, false, true);
        change.setPadding(dp(10), dp(8), dp(4), dp(8));
        styleRow.addView(change);
        styleRow.setOnClickListener(v -> showStyleDialog(false, null, null));

        // upload card (hidden initially)
        uploadCard = new LinearLayout(this);
        uploadCard.setOrientation(LinearLayout.VERTICAL);
        uploadCard.setBackground(Ui.round(Ui.CARD, dp(16), Ui.LINE, 1));
        uploadCard.setPadding(dp(16), dp(14), dp(16), dp(14));
        uploadCard.setVisibility(View.GONE);
        LinearLayout.LayoutParams uclp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        uclp.topMargin = dp(12);
        col.addView(uploadCard, uclp);

        uploadStateTv = Ui.tv(this, "正在上传视频…", 15f, Ui.TEXT, false, true);
        uploadCard.addView(uploadStateTv);
        uploadProgress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        uploadProgress.setMax(100);
        uploadProgress.setProgressTintList(ColorStateList.valueOf(Ui.RED));
        uploadProgress.setProgressBackgroundTintList(ColorStateList.valueOf(Ui.LINE));
        LinearLayout.LayoutParams uplp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(6));
        uplp.topMargin = dp(10);
        uploadCard.addView(uploadProgress, uplp);
        uploadDetailTv = Ui.tv(this, "", 12f, Ui.TEXT2, false, false);
        LinearLayout.LayoutParams udlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        udlp.topMargin = dp(8);
        uploadCard.addView(uploadDetailTv, udlp);

        // buttons
        reviewButtons = new LinearLayout(this);
        reviewButtons.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rlp.topMargin = dp(14);
        col.addView(reviewButtons, rlp);

        primaryBtn = Ui.pillButton(this, "生成看宅报告", Ui.RED_DEEP, 0xFFFFF6E8, 56, 28);
        primaryBtn.setOnClickListener(v -> {
            if (!uploading) {
                if (recordedFile == null || !recordedFile.exists()) {
                    toast("没有找到刚才的视频，请重拍一次");
                    return;
                }
                if (!ensureStyleParams()) return;
                startUploadAndAnalyze();
            }
        });
        reviewButtons.setVisibility(View.VISIBLE);
        reviewButtons.addView(primaryBtn, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(56)));

        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_HORIZONTAL);
        LinearLayout.LayoutParams rlp2 = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rlp2.topMargin = dp(10);
        reviewButtons.addView(row, rlp2);
        TextView retake = ghostChip("重拍");
        retake.setOnClickListener(v -> showRecordScreen());
        row.addView(retake);
        TextView homeBtn = ghostChip("回首页");
        LinearLayout.LayoutParams hlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hlp.leftMargin = dp(10);
        row.addView(homeBtn, hlp);
        homeBtn.setOnClickListener(v -> showHome());
    }

    private static String mmss(long ms) {
        long s = Math.max(0, ms / 1000);
        return String.format(Locale.US, "%d:%02d", s / 60, s % 60);
    }

    private void startUploadAndAnalyze() {
        if (uploading) return;
        uploading = true;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        generation++;
        final int gen = generation;
        final String base = ApiClient.baseUrl(this);
        final File file = recordedFile;

        reviewButtons.setVisibility(View.GONE);
        uploadCard.setVisibility(View.VISIBLE);
        uploadProgress.setIndeterminate(false);
        uploadProgress.setProgress(0);
        uploadStateTv.setText("正在上传视频…");
        uploadDetailTv.setText(String.format(Locale.US, "0.0 MB / %.1f MB", file.length() / 1048576.0));
        primaryBtn.setText("生成看宅报告");

        final String style = selectedStyle;
        final String sSitting = style == STYLE_BAZHAI ? bazhaiSitting : (style == STYLE_FEIXING ? feixingSitting : "");
        final int sPeriod = style == STYLE_FEIXING ? feixingPeriod : 0;
        new Thread(() -> {
            try {
                JSONObject job = ApiClient.upload(base, file, style, sSitting, sPeriod, (sent, total) -> ui.post(() -> {
                    if (gen != generation || !"review".equals(screen)) return;
                    int pct = (int) Math.min(100, sent * 100 / Math.max(1, total));
                    uploadProgress.setProgress(pct);
                    uploadStateTv.setText("正在上传视频… " + pct + "%");
                    uploadDetailTv.setText(String.format(Locale.US, "%.1f MB / %.1f MB", sent / 1048576.0, total / 1048576.0));
                }));
                final String jobId = job.getString("id");
                ui.post(() -> {
                    if (gen != generation) return;
                    uploadProgress.setProgress(2);
                    uploadStateTv.setText("已收到，正在准备分析…");
                    uploadDetailTv.setText("正在排队，请稍候");
                });
                pollJob(base, jobId, gen);
            } catch (Exception e) {
                final String msg = friendlyError(e);
                ui.post(() -> {
                    if (gen != generation) return;
                    uploadFailed("上传失败", msg);
                });
            }
        }, "upload-thread").start();
    }

    private void pollJob(String base, String jobId, int gen) {
        if (gen != generation || !"review".equals(screen)) return;
        new Thread(() -> {
            try {
                JSONObject j = ApiClient.getJob(base, jobId);
                ui.post(() -> {
                    if (gen != generation || !"review".equals(screen)) return;
                    boolean finished = handleJobUpdate(base, j);
                    if (!finished) ui.postDelayed(() -> pollJob(base, jobId, gen), 1500);
                });
            } catch (Exception e) {
                ui.post(() -> {
                    if (gen != generation || !"review".equals(screen)) return;
                    if (uploadDetailTv != null) uploadDetailTv.setText("等待服务器响应，正在重试…");
                    ui.postDelayed(() -> pollJob(base, jobId, gen), 2500);
                });
            }
        }, "poll-thread").start();
    }

    /** @return true if the job reached a terminal state. */
    private boolean handleJobUpdate(String base, JSONObject j) {
        String status = j.optString("status", "");
        if ("done".equals(status)) {
            uploading = false;
            uploadProgress.setIndeterminate(false);
            uploadProgress.setProgress(100);
            uploadStateTv.setText("报告已生成");
            uploadDetailTv.setText("正在打开…");
            final String id = j.optString("id");
            ApiClient.addHistory(this, id, j.optString("title"), base, j.optString("style_label", ""));
            final int gen = generation;
            ui.postDelayed(() -> {
                if (gen == generation && "review".equals(screen)) showReport(base, id);
            }, 450);
            return true;
        }
        if ("error".equals(status)) {
            uploadFailed("分析失败", j.optString("error", "未知错误"));
            return true;
        }
        String msg = j.optString("message", "正在分析…");
        final String st = j.optString("status", "");
        if (uploadStateTv != null) uploadStateTv.setText(msg);
        if (uploadProgress != null) {
            uploadProgress.setIndeterminate(false);
            uploadProgress.setProgress(Math.max(2, j.optInt("progress", 2)));
        }
        String detail = detailForStatus(st);
        if ("queued".equals(st)) detail = "前面还有任务，马上轮到你";
        if (uploadDetailTv != null) uploadDetailTv.setText(detail);
        return false;
    }

    private static String detailForStatus(String st) {
        if ("queued".equals(st)) return "前面还有任务，马上轮到你";
        if ("transcribing".equals(st)) return "正在本机把你的语音转成文字";
        if ("watching".equals(st)) return "AI 正在一段段看你的走拍画面";
        if ("thinking".equals(st)) return "正在按所选风格综合画面与解说";
        if ("rendering".equals(st)) return "快好了，正在整理图文报告";
        return "请稍候";
    }

    private void uploadFailed(String title, String msg) {
        uploading = false;
        if (uploadStateTv != null) uploadStateTv.setText(title);
        if (uploadDetailTv != null) uploadDetailTv.setText(msg == null ? "" : msg);
        if (uploadProgress != null) {
            uploadProgress.setIndeterminate(false);
            uploadProgress.setProgress(0);
        }
        if (reviewButtons != null) reviewButtons.setVisibility(View.VISIBLE);
        if (primaryBtn != null) primaryBtn.setText("重试");
    }

    private String friendlyError(Exception e) {
        String m = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
        return m + "\n请检查手机和电脑是否在同一个 Wi-Fi，或到“服务器设置”里测试连接。";
    }

    // ------------------------------------------------------------ REPORT
    private void showReport(String base, String id) {
        generation++;
        stopTimers();
        releaseCamera();
        clearKeepScreenOn();
        discardRecordedFile();
        screen = "report";
        reportBase = base;
        reportJobId = id;

        if (webView != null) {
            try {
                webView.stopLoading();
                webView.destroy();
            } catch (Exception ignored) {}
            webView = null;
        }

        root.removeAllViews();
        root.setBackgroundColor(Ui.PAPER);

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        root.addView(col, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // dark top bar
        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.setBackgroundColor(0xFF17211B);
        top.setPadding(dp(10), dp(6), dp(10), dp(6));
        TextView back = circleTextBtn("‹", 24f);
        back.setOnClickListener(v -> showHome());
        top.addView(back, new LinearLayout.LayoutParams(dp(40), dp(40)));
        TextView title = Ui.tv(this, "看宅报告", 16.5f, Ui.TEXT, false, true);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        tlp.leftMargin = dp(6);
        top.addView(title, tlp);
        top.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1f));
        TextView restyle = Ui.tv(this, "换风格", 13.5f, Ui.GOLD, false, true);
        restyle.setPadding(dp(10), dp(9), dp(10), dp(9));
        restyle.setOnClickListener(v -> showStyleDialog(true, reportBase, reportJobId));
        top.addView(restyle);
        TextView again = Ui.tv(this, "再测一次", 13.5f, Ui.GOLD, false, true);
        again.setPadding(dp(10), dp(9), dp(8), dp(9));
        again.setOnClickListener(v -> {
            if (hasPermissions()) showRecordScreen();
            else showHome();
        });
        top.addView(again);
        col.addView(top, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(54)));

        webProgress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        webProgress.setIndeterminate(true);
        webProgress.setProgressTintList(ColorStateList.valueOf(Ui.RED));
        col.addView(webProgress, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(3)));

        FrameLayout webWrap = new FrameLayout(this);
        col.addView(webWrap, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        webView = new WebView(this);
        webView.setBackgroundColor(Ui.PAPER);
        webWrap.addView(webView, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        reportErrorTv = Ui.tv(this, "", 14f, Ui.TEXT2, false, false);
        reportErrorTv.setGravity(Gravity.CENTER);
        reportErrorTv.setPadding(dp(28), dp(28), dp(28), dp(28));
        reportErrorTv.setVisibility(View.GONE);
        reportErrorTv.setClickable(true);
        reportErrorTv.setOnClickListener(v -> {
            if (webView == null) return;
            reportErrorTv.setVisibility(View.GONE);
            webProgress.setVisibility(View.VISIBLE);
            webView.loadUrl(reportBase + "/report/" + reportJobId + "?v=" + System.currentTimeMillis());
        });
        webWrap.addView(reportErrorTv, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER));

        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setLoadWithOverviewMode(true);
        ws.setUseWideViewPort(true);
        ws.setSupportZoom(false);
        ws.setBuiltInZoomControls(false);
        ws.setDisplayZoomControls(false);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                if (webProgress != null) webProgress.setVisibility(View.GONE);
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                if (request != null && request.isForMainFrame()) {
                    if (webProgress != null) webProgress.setVisibility(View.GONE);
                    if (reportErrorTv != null) {
                        reportErrorTv.setText("报告加载失败：" + (error != null ? error.getDescription() : "") + "\n\n点这里重新加载");
                        reportErrorTv.setVisibility(View.VISIBLE);
                    }
                }
            }
        });

        webView.loadUrl(base + "/report/" + id + "?v=" + System.currentTimeMillis());
    }

    // ------------------------------------------------------------ HISTORY
    private void showHistory() {
        generation++;
        stopTimers();
        releaseCamera();
        clearKeepScreenOn();
        screen = "history";
        root.removeAllViews();
        root.setBackgroundColor(Ui.BG);

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(16), dp(12), dp(16), dp(20));
        root.addView(col, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        LinearLayout top = new LinearLayout(this);
        top.setGravity(Gravity.CENTER_VERTICAL);
        TextView back = circleTextBtn("‹", 24f);
        back.setOnClickListener(v -> showHome());
        top.addView(back, new LinearLayout.LayoutParams(dp(40), dp(40)));
        TextView title = Ui.tv(this, "看宅记录", 17f, Ui.TEXT, false, true);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        tlp.leftMargin = dp(10);
        top.addView(title, tlp);
        col.addView(top);

        ScrollView sv = new ScrollView(this);
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(0, dp(14), 0, dp(10));
        sv.addView(list, new ScrollView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
        slp.topMargin = dp(8);
        col.addView(sv, slp);

        JSONArray hist = ApiClient.history(this);
        if (hist.length() == 0) {
            TextView empty = Ui.tv(this, "还没有看宅记录。\n回到首页，点“开始看宅”，走一圈、说几句，\n这里就会出现你的第一份报告。", 14f, Ui.TEXT2, false, false);
            empty.setGravity(Gravity.CENTER);
            empty.setLineSpacing(dp(5), 1f);
            list.addView(empty, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(260)));
            return;
        }
        SimpleDateFormat fmt = new SimpleDateFormat("M月d日 HH:mm", Locale.CHINA);
        for (int i = 0; i < hist.length(); i++) {
            JSONObject o = hist.optJSONObject(i);
            if (o == null) continue;
            final String itemBase = o.optString("base", ApiClient.baseUrl(this));
            final String itemId = o.optString("id");
            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setPadding(dp(16), dp(14), dp(16), dp(14));
            card.setBackground(Ui.rippleStroke(Ui.CARD, dp(16), Ui.LINE, 1, 0x33FFFFFF));
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            clp.bottomMargin = dp(10);
            list.addView(card, clp);

            card.addView(Ui.tv(this, o.optString("title", "陪你看宅报告"), 16f, Ui.TEXT, true, true));
            String host = itemBase.replaceFirst("^https?://", "");
            String styleLabel = o.optString("style_label", "");
            String meta = fmt.format(new Date(o.optLong("time", System.currentTimeMillis()))) + " · " + host + (styleLabel.isEmpty() ? "" : " · " + styleLabel);
            TextView m = Ui.tv(this, meta, 12f, Ui.TEXT2, false, false);
            LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            mlp.topMargin = dp(6);
            card.addView(m, mlp);
            card.setOnClickListener(v -> {
                if (itemId.isEmpty()) return;
                showReport(itemBase, itemId);
            });
        }
    }

    // ------------------------------------------------------------ REPORT STYLE
    private static int indexOf(String[] arr, String v) {
        if (v == null) return -1;
        for (int i = 0; i < arr.length; i++) if (arr[i].equals(v)) return i;
        return -1;
    }

    private static int indexOfInt(int[] arr, int v) {
        for (int i = 0; i < arr.length; i++) if (arr[i] == v) return i;
        return -1;
    }

    private static String styleShortLabel(String style) {
        if (STYLE_BAZHAI.equals(style)) return "八宅";
        if (STYLE_FEIXING.equals(style)) return "玄空飞星";
        return "现代派";
    }

    private String styleSummaryText() {
        if (STYLE_BAZHAI.equals(selectedStyle)) {
            int idx = indexOf(BAZHAI_CODES, bazhaiSitting);
            return "八宅 · " + (idx >= 0 ? BAZHAI_LABELS[idx] : "需选择房屋坐向");
        }
        if (STYLE_FEIXING.equals(selectedStyle)) {
            int si = indexOf(FEIXING_CODES, feixingSitting);
            int pi = indexOfInt(FEIXING_PERIODS, feixingPeriod);
            if (si < 0 || pi < 0) return "玄空飞星 · 需选择坐向和元运";
            String p = FEIXING_PERIOD_LABELS[pi];
            int cut = p.indexOf("（");
            if (cut > 0) p = p.substring(0, cut);
            String s = FEIXING_LABELS[si];
            cut = s.indexOf("（");
            if (cut > 0) s = s.substring(0, cut);
            return "玄空飞星 · " + p + " · " + s;
        }
        return "现代派 · 形势派 + 现代居住常识";
    }

    /** Make sure the selected style's required parameters exist; opens the style dialog when missing. */
    private boolean ensureStyleParams() {
        if (STYLE_BAZHAI.equals(selectedStyle) && indexOf(BAZHAI_CODES, bazhaiSitting) < 0) {
            toast("请先选择八宅的房屋坐向");
            showStyleDialog(false, null, null);
            return false;
        }
        if (STYLE_FEIXING.equals(selectedStyle)
                && (indexOf(FEIXING_CODES, feixingSitting) < 0 || indexOfInt(FEIXING_PERIODS, feixingPeriod) < 0)) {
            toast("请先选择玄空飞星的坐向和元运");
            showStyleDialog(false, null, null);
            return false;
        }
        return true;
    }

    private Spinner makeSpinner(String[] items, int selection) {
        Spinner sp = new Spinner(this);
        ArrayAdapter<String> ad = new ArrayAdapter<String>(this, android.R.layout.simple_spinner_item, items) {
            @Override
            public View getView(int position, View convertView, ViewGroup parent) {
                TextView t = (TextView) super.getView(position, convertView, parent);
                t.setTextColor(Ui.TEXT);
                t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
                t.setSingleLine(true);
                t.setEllipsize(TextUtils.TruncateAt.END);
                t.setPadding(dp(12), dp(9), dp(12), dp(9));
                t.setBackground(Ui.round(0xFF0F1613, dp(10), Ui.LINE, 1));
                return t;
            }

            @Override
            public View getDropDownView(int position, View convertView, ViewGroup parent) {
                TextView t = (TextView) super.getDropDownView(position, convertView, parent);
                t.setTextColor(Ui.TEXT);
                t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
                t.setPadding(dp(14), dp(11), dp(14), dp(11));
                t.setBackgroundColor(0xFF17211B);
                return t;
            }
        };
        ad.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        sp.setAdapter(ad);
        if (selection >= 0 && selection < items.length) sp.setSelection(selection, false);
        return sp;
    }

    private TextView labeledTitle(String text) {
        TextView t = Ui.tv(this, text, 12.5f, Ui.TEXT2, false, true);
        return t;
    }

    private void showStyleDialog(boolean reanalyze, String sourceBase, String sourceJobId) {
        final String[] sel = {selectedStyle};

        ScrollView sv = new ScrollView(this);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(6), dp(20), dp(4));
        sv.addView(box, new ScrollView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        box.addView(Ui.tv(this, "选一种看宅的口径，报告的结构和配图不变，解读方式不同。", 12f, Ui.TEXT2, false, false));

        final String[] codes = {STYLE_MODERN, STYLE_BAZHAI, STYLE_FEIXING};
        final String[] names = {"现代派", "八宅", "玄空飞星"};
        final String[] descs = {
                "形势派 + 现代居住常识（目前的）：采光、通风、动线、安全与居住体验",
                "以整栋坐山定宅卦，看四吉方／四凶方与房间功能是否合位",
                "按三元九运与 24 山坐向排飞星盘，看当旺山星／向星落在哪一宫"
        };
        final LinearLayout[] cards = new LinearLayout[3];
        final TextView[] dots = new TextView[3];

        for (int i = 0; i < 3; i++) {
            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setPadding(dp(13), dp(11), dp(13), dp(11));
            card.setTag(codes[i]);
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            clp.topMargin = dp(9);
            box.addView(card, clp);

            LinearLayout head = new LinearLayout(this);
            head.setGravity(Gravity.CENTER_VERTICAL);
            TextView dot = Ui.tv(this, "●", 11f, Ui.GOLD, false, false);
            head.addView(dot);
            TextView title = Ui.tv(this, names[i], 15.5f, Ui.TEXT, false, true);
            LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            tlp.leftMargin = dp(7);
            head.addView(title, tlp);
            card.addView(head);

            TextView d = Ui.tv(this, descs[i], 12f, Ui.TEXT2, false, false);
            d.setLineSpacing(dp(2), 1f);
            LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            dlp.topMargin = dp(4);
            card.addView(d, dlp);
            cards[i] = card;
            dots[i] = dot;
        }

        // ---- 八宅 params
        final LinearLayout bzPanel = new LinearLayout(this);
        bzPanel.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams plp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        plp.topMargin = dp(12);
        box.addView(bzPanel, plp);
        bzPanel.addView(labeledTitle("房屋坐向（以整栋房屋坐山为准）"));
        String[] bzItems = new String[BAZHAI_LABELS.length + 1];
        bzItems[0] = "请选择坐向…";
        System.arraycopy(BAZHAI_LABELS, 0, bzItems, 1, BAZHAI_LABELS.length);
        final Spinner bzSp = makeSpinner(bzItems, indexOf(BAZHAI_CODES, bazhaiSitting) + 1);
        LinearLayout.LayoutParams spLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        spLp.topMargin = dp(6);
        bzPanel.addView(bzSp, spLp);
        TextView bzHint = Ui.tv(this, "坐北朝南＝坎宅，坐山在正北。不确定时可先按楼栋或客厅主窗的大致朝向选；同一栋上下层共用同一宅卦，本版不看个人命卦。", 11.5f, Ui.TEXT2, false, false);
        bzHint.setLineSpacing(dp(2), 1f);
        LinearLayout.LayoutParams hlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hlp.topMargin = dp(6);
        bzPanel.addView(bzHint, hlp);

        // ---- 玄空飞星 params
        final LinearLayout fxPanel = new LinearLayout(this);
        fxPanel.setOrientation(LinearLayout.VERTICAL);
        box.addView(fxPanel, plp);
        fxPanel.addView(labeledTitle("坐向（24 山 · 正向下卦）"));
        String[] fxItems = new String[FEIXING_LABELS.length + 1];
        fxItems[0] = "请选择坐向…";
        System.arraycopy(FEIXING_LABELS, 0, fxItems, 1, FEIXING_LABELS.length);
        final Spinner fxSitSp = makeSpinner(fxItems, indexOf(FEIXING_CODES, feixingSitting) + 1);
        fxPanel.addView(fxSitSp, spLp);

        TextView perLab = labeledTitle("建造／大修元运");
        LinearLayout.LayoutParams plp2 = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        plp2.topMargin = dp(11);
        fxPanel.addView(perLab, plp2);
        String[] perItems = new String[FEIXING_PERIOD_LABELS.length + 1];
        perItems[0] = "请选择元运…";
        System.arraycopy(FEIXING_PERIOD_LABELS, 0, perItems, 1, FEIXING_PERIOD_LABELS.length);
        final Spinner fxPerSp = makeSpinner(perItems, indexOfInt(FEIXING_PERIODS, feixingPeriod) + 1);
        fxPanel.addView(fxPerSp, spLp);
        TextView fxHint = Ui.tv(this, "三元九运每运 20 年：九运 2024–2043、八运 2004–2023、七运 1984–2003……以整体建造或大修年份为准；上下层共用一盘，不计兼向替卦。", 11.5f, Ui.TEXT2, false, false);
        fxHint.setLineSpacing(dp(2), 1f);
        fxPanel.addView(fxHint, hlp);

        final Runnable[] refresh = new Runnable[1];
        refresh[0] = () -> {
            for (int i = 0; i < 3; i++) {
                boolean on = codes[i].equals(sel[0]);
                cards[i].setBackground(on
                        ? Ui.round(0xFF24382C, dp(12), Ui.GOLD, dp(1.5f))
                        : Ui.round(Ui.CARD, dp(12), Ui.LINE, 1));
                dots[i].setTextColor(on ? Ui.GOLD : 0xFF48584E);
            }
            bzPanel.setVisibility(STYLE_BAZHAI.equals(sel[0]) ? View.VISIBLE : View.GONE);
            fxPanel.setVisibility(STYLE_FEIXING.equals(sel[0]) ? View.VISIBLE : View.GONE);
        };
        for (LinearLayout card : cards) {
            card.setClickable(true);
            card.setOnClickListener(v -> {
                sel[0] = (String) v.getTag();
                refresh[0].run();
            });
        }
        refresh[0].run();

        final AlertDialog dialog = new AlertDialog.Builder(this)
                .setView(sv)
                .setPositiveButton(reanalyze ? "用这个风格重看" : "选好了", null)
                .setNegativeButton("取消", null)
                .create();
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String s = sel[0];
            int bzi = bzSp.getSelectedItemPosition();
            int fxi = fxSitSp.getSelectedItemPosition();
            int fpi = fxPerSp.getSelectedItemPosition();
            if (STYLE_BAZHAI.equals(s) && bzi <= 0) {
                toast("请先选择房屋坐向");
                return;
            }
            if (STYLE_FEIXING.equals(s) && (fxi <= 0 || fpi <= 0)) {
                toast("请先选择坐向和元运");
                return;
            }
            selectedStyle = s;
            if (STYLE_BAZHAI.equals(s)) bazhaiSitting = BAZHAI_CODES[bzi - 1];
            if (STYLE_FEIXING.equals(s)) {
                feixingSitting = FEIXING_CODES[fxi - 1];
                feixingPeriod = FEIXING_PERIODS[fpi - 1];
            }
            dialog.dismiss();
            if (reanalyze) {
                startReanalyze(sourceBase, sourceJobId);
            } else if (styleSummaryTv != null) {
                styleSummaryTv.setText(styleSummaryText());
            }
        }));
        dialog.show();
    }

    /** Re-run analysis on the server's saved video with the selected style (no re-recording). */
    private void startReanalyze(String base, String sourceId) {
        generation++;
        stopTimers();
        releaseCamera();
        clearKeepScreenOn();
        discardRecordedFile();
        screen = "restyle";
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        final int gen = generation;
        final String style = selectedStyle;
        final String sSitting = STYLE_BAZHAI.equals(style) ? bazhaiSitting : (STYLE_FEIXING.equals(style) ? feixingSitting : "");
        final int sPeriod = STYLE_FEIXING.equals(style) ? feixingPeriod : 0;

        root.removeAllViews();
        root.setBackgroundColor(Ui.BG);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setPadding(dp(24), dp(46), dp(24), dp(28));
        root.addView(col, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        TextView kicker = Ui.tv(this, "换风格重看", 12f, Ui.GOLD, false, true);
        kicker.setLetterSpacing(0.18f);
        col.addView(kicker);
        TextView title = Ui.tv(this, "正在用「" + styleShortLabel(style) + "」重看这次走拍", 22f, Ui.TEXT, true, true);
        title.setGravity(Gravity.CENTER);
        title.setLineSpacing(dp(5), 1f);
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        tlp.topMargin = dp(12);
        col.addView(title, tlp);
        TextView sub = Ui.tv(this, "复用刚才的视频，不用重新走一遍。\n通常需要 2–3 分钟，请让手机保持亮屏。", 13f, Ui.TEXT2, false, false);
        sub.setGravity(Gravity.CENTER);
        sub.setLineSpacing(dp(4), 1f);
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        slp.topMargin = dp(10);
        col.addView(sub, slp);

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(Ui.round(Ui.CARD, dp(16), Ui.LINE, 1));
        card.setPadding(dp(16), dp(14), dp(16), dp(14));
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        clp.topMargin = dp(26);
        col.addView(card, clp);

        uploadStateTv = Ui.tv(this, "正在提交…", 15f, Ui.TEXT, false, true);
        card.addView(uploadStateTv);
        uploadProgress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        uploadProgress.setMax(100);
        uploadProgress.setProgress(0);
        uploadProgress.setProgressTintList(ColorStateList.valueOf(Ui.RED));
        uploadProgress.setProgressBackgroundTintList(ColorStateList.valueOf(Ui.LINE));
        LinearLayout.LayoutParams uplp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(6));
        uplp.topMargin = dp(10);
        card.addView(uploadProgress, uplp);
        uploadDetailTv = Ui.tv(this, "正在用同一段视频重新分析", 12f, Ui.TEXT2, false, false);
        LinearLayout.LayoutParams dlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        dlp.topMargin = dp(8);
        card.addView(uploadDetailTv, dlp);

        TextView cancel = ghostChip("取消，回到原报告");
        LinearLayout.LayoutParams canlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        canlp.topMargin = dp(20);
        canlp.gravity = Gravity.CENTER_HORIZONTAL;
        col.addView(cancel, canlp);
        cancel.setOnClickListener(v -> showReport(reportBase, reportJobId));

        new Thread(() -> {
            try {
                JSONObject j = ApiClient.reanalyze(base, sourceId, style, sSitting, sPeriod);
                final String newId = j.optString("id");
                ui.post(() -> {
                    if (gen != generation || !"restyle".equals(screen)) return;
                    if (uploadStateTv != null) uploadStateTv.setText("已收到，正在排队…");
                    if (uploadDetailTv != null) uploadDetailTv.setText("用新风格重新看同一段视频");
                });
                pollRestyle(base, newId, gen);
            } catch (Exception e) {
                final String msg = friendlyError(e);
                ui.post(() -> {
                    if (gen != generation || !"restyle".equals(screen)) return;
                    if (uploadStateTv != null) uploadStateTv.setText("换风格失败");
                    if (uploadDetailTv != null) uploadDetailTv.setText(msg);
                    if (uploadProgress != null) uploadProgress.setVisibility(View.GONE);
                });
            }
        }, "restyle-thread").start();
    }

    private void pollRestyle(String base, String jobId, int gen) {
        if (gen != generation || !"restyle".equals(screen)) return;
        new Thread(() -> {
            try {
                JSONObject j = ApiClient.getJob(base, jobId);
                ui.post(() -> {
                    if (gen != generation || !"restyle".equals(screen)) return;
                    String st = j.optString("status", "");
                    if ("done".equals(st)) {
                        uploadProgress.setIndeterminate(false);
                        uploadProgress.setProgress(100);
                        uploadStateTv.setText("新报告已生成");
                        uploadDetailTv.setText("正在打开…");
                        ApiClient.addHistory(this, jobId, j.optString("title"), base, j.optString("style_label", ""));
                        ui.postDelayed(() -> {
                            if (gen == generation && "restyle".equals(screen)) showReport(base, jobId);
                        }, 450);
                        return;
                    }
                    if ("error".equals(st)) {
                        uploadProgress.setVisibility(View.GONE);
                        uploadStateTv.setText("换风格失败");
                        uploadDetailTv.setText(j.optString("error", "未知错误"));
                        return;
                    }
                    uploadStateTv.setText(j.optString("message", "正在分析…"));
                    if (uploadProgress != null) {
                        uploadProgress.setIndeterminate(false);
                        uploadProgress.setProgress(Math.max(2, j.optInt("progress", 2)));
                    }
                    uploadDetailTv.setText(detailForStatus(st));
                    ui.postDelayed(() -> pollRestyle(base, jobId, gen), 1500);
                });
            } catch (Exception e) {
                ui.post(() -> {
                    if (gen != generation || !"restyle".equals(screen)) return;
                    if (uploadDetailTv != null) uploadDetailTv.setText("等待服务器响应，正在重试…");
                    ui.postDelayed(() -> pollRestyle(base, jobId, gen), 2500);
                });
            }
        }, "restyle-poll").start();
    }

    // ------------------------------------------------------------ SETTINGS
    private void showSettingsDialog() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(22), dp(10), dp(22), dp(4));

        TextView label = Ui.tv(this, "分析服务地址（手机需要能访问到运行服务的电脑）", 12.5f, Ui.TEXT2, false, false);
        box.addView(label);

        final EditText et = new EditText(this);
        et.setSingleLine(true);
        et.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        SharedPreferences sp = getSharedPreferences(ApiClient.PREFS, MODE_PRIVATE);
        String savedUrl = sp.getString(ApiClient.KEY_URL, "");
        if (savedUrl.isEmpty()) {
            et.setText("");
            et.setHint(ApiClient.DEFAULT_URL);
        } else {
            et.setText(savedUrl);
            et.setSelection(et.getText().length());
        }
        et.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
        et.setTextColor(Ui.TEXT);
        et.setHintTextColor(0xFF6F6759);
        et.setBackground(Ui.round(0xFF0F1613, dp(10), Ui.LINE, 1));
        et.setPadding(dp(12), dp(10), dp(12), dp(10));
        LinearLayout.LayoutParams elp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        elp.topMargin = dp(8);
        box.addView(et, elp);

        final TextView status = Ui.tv(this, "提示：填写运行分析服务的电脑地址（同一 Wi-Fi 下电脑的局域网 IP + 端口，默认 8790），可先点“测试连接”。", 12f, Ui.TEXT2, false, false);
        status.setLineSpacing(dp(3), 1f);
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        slp.topMargin = dp(10);
        box.addView(status, slp);

        final AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("服务器设置")
                .setView(box)
                .setPositiveButton("保存", null)
                .setNeutralButton("测试连接", null)
                .setNegativeButton("取消", null)
                .create();
        dialog.setOnShowListener(d -> {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
                ApiClient.setBaseUrl(this, et.getText().toString());
                dialog.dismiss();
                showHome();
            });
            dialog.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(v -> {
                final String base = ApiClient.normalize(et.getText().toString());
                status.setText("正在连接 " + base + " …");
                new Thread(() -> {
                    try {
                        final JSONObject h = ApiClient.health(base);
                        runOnUiThread(() -> status.setText("✓ 连接成功\n模型：" + h.optString("model") + " · 语音：" + h.optString("asr_model")));
                    } catch (Exception e) {
                        final String m = e.getMessage() == null ? e.getClass().getSimpleName() : e.getMessage();
                        runOnUiThread(() -> status.setText("✗ 连接失败：" + m + "\n请确认手机和电脑在同一个 Wi-Fi、服务已启动、地址和端口正确。"));
                    }
                }, "health-thread").start();
            });
        });
        dialog.show();
    }
}
