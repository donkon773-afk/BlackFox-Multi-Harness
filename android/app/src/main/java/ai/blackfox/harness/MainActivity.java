package ai.blackfox.harness;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.view.WindowInsets;
import android.webkit.ConsoleMessage;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.window.OnBackInvokedDispatcher;

import org.json.JSONObject;

import java.util.ArrayList;

/**
 * Оболочка BlackFox Multi-Harness: WebView с интерфейсом из assets/web плюс то,
 * чего нет в веб-странице: голосовой ввод, уведомления, сопряжение по ссылке, кнопка «Назад».
 */
public class MainActivity extends Activity {
    private static final int REQ_VOICE = 41;

    private WebView web;
    private FrameLayout root;
    private SharedPreferences prefs;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        prefs = getSharedPreferences("harness", MODE_PRIVATE);
        readPairing(getIntent());

        root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#14171C"));
        web = new WebView(this);
        web.setBackgroundColor(Color.parseColor("#14171C"));
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));
        setContentView(root);
        applyInsets();

        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setAllowFileAccess(true);
        // Страница лежит в file://, а хаб — по http в домашней сети.
        ws.setAllowUniversalAccessFromFileURLs(true);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);
        ws.setMediaPlaybackRequiresUserGesture(false);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                // Ссылки из ответов агентов открываем в браузере: в этом окне живёт мост к телефону.
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, request.getUrl()));
                } catch (ActivityNotFoundException e) {
                    // открыть нечем
                }
                return true;
            }

            @Override public void onPageFinished(WebView view, String url) {
                openFromIntent(getIntent(), 700);
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onConsoleMessage(ConsoleMessage m) { return true; }
        });
        web.addJavascriptInterface(new Bridge(), "HarnessNative");
        web.loadUrl("file:///android_asset/web/index.html");

        WatchService.createChannels(this);
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 7);
        }
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::handleBack);
        }
    }

    /** targetSdk 35+ рисует под системными панелями — отодвигаем страницу от них и от клавиатуры. */
    private void applyInsets() {
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            int l, t, r, b;
            if (Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets i = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime()
                        | WindowInsets.Type.displayCutout());
                l = i.left; t = i.top; r = i.right; b = i.bottom;
            } else {
                l = insets.getSystemWindowInsetLeft(); t = insets.getSystemWindowInsetTop();
                r = insets.getSystemWindowInsetRight(); b = insets.getSystemWindowInsetBottom();
            }
            v.setPadding(l, t, r, b);
            // Отступы уже учтены здесь. Без CONSUMED WebView получает их ещё раз
            // через env(safe-area-inset-*) и под полем ввода остаётся пустая полоса.
            if (Build.VERSION.SDK_INT >= 30) return WindowInsets.CONSUMED;
            return insets.consumeSystemWindowInsets();
        });
    }

    private void handleBack() {
        web.evaluateJavascript("window.harnessBack ? window.harnessBack() : false", value -> {
            if (!"true".equals(value)) moveTaskToBack(true);
        });
    }

    @Override
    protected void onStart() {
        super.onStart();
        WatchService.appVisible = true;
    }

    @Override
    protected void onStop() {
        WatchService.appVisible = false;
        super.onStop();
    }

    /** Нажатие на уведомление открывает тот чат, где закончился ход. */
    private void openFromIntent(Intent intent, long delayMs) {
        String id = intent == null ? null : intent.getStringExtra("open");
        if (id == null) return;
        intent.removeExtra("open");
        String kind = id.startsWith("r_") ? "r" : "s";
        web.postDelayed(() -> web.evaluateJavascript("window.onOpenChat && window.onOpenChat("
                + JSONObject.quote(kind) + "," + JSONObject.quote(id) + ")", null), delayMs);
    }

    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() {
        handleBack();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        openFromIntent(intent, 0);
        if (readPairing(intent)) {
            String url = prefs.getString("url", ""), token = prefs.getString("token", "");
            String name = prefs.getString("name", "");
            // Страница сама добавит устройство в список: «fresh» больше не нужен.
            prefs.edit().putBoolean("fresh", false).apply();
            web.evaluateJavascript("window.onPairing && window.onPairing(" + JSONObject.quote(url) + ","
                    + JSONObject.quote(token) + "," + JSONObject.quote(name) + ")", null);
        }
    }

    /** bfharness://pair?url=http://192.168.0.164:5833&token=… — хаб может прислать через adb или QR. */
    private boolean readPairing(Intent intent) {
        if (intent == null || intent.getData() == null) return false;
        Uri u = intent.getData();
        if (!"bfharness".equals(u.getScheme())) return false;
        String url = u.getQueryParameter("url"), token = u.getQueryParameter("token");
        if (url == null || token == null || url.isEmpty() || token.isEmpty()) return false;
        if (!url.startsWith("http://") && !url.startsWith("https://")) return false;
        String name = u.getQueryParameter("name");
        prefs.edit().putString("url", url).putString("token", token)
                .putString("name", name == null ? "" : name).putBoolean("fresh", true).apply();
        return true;
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req != REQ_VOICE) return;
        String text = "";
        if (res == RESULT_OK && data != null) {
            ArrayList<String> r = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (r != null && !r.isEmpty()) text = r.get(0);
        }
        web.evaluateJavascript("window.onVoiceResult && window.onVoiceResult(" + JSONObject.quote(text) + ")", null);
    }

    @Override
    protected void onDestroy() {
        if (web != null) web.destroy();
        super.onDestroy();
    }

    /** Методы, доступные странице как window.HarnessNative. */
    private class Bridge {
        @JavascriptInterface
        public String getPairing() {
            if (!prefs.getBoolean("fresh", false)) return "{}";
            prefs.edit().putBoolean("fresh", false).apply();
            try {
                return new JSONObject().put("url", prefs.getString("url", ""))
                        .put("token", prefs.getString("token", ""))
                        .put("name", prefs.getString("name", "")).toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        @JavascriptInterface
        public void copy(String text) {
            getSystemService(ClipboardManager.class)
                    .setPrimaryClip(ClipData.newPlainText("BlackFox", text));
        }

        @JavascriptInterface
        public void watchTurns(String url, String token) {
            Intent i = new Intent(MainActivity.this, WatchService.class)
                    .putExtra("url", url).putExtra("token", token);
            try {
                startForegroundService(i);
            } catch (RuntimeException e) {
                // Android запрещает запуск из фона: уведомление появится со следующего хода.
            }
        }

        @JavascriptInterface
        public void setLang(String lang) {
            String normalized = ("en".equals(lang) || "uk".equals(lang) || "ru".equals(lang)) ? lang : "";
            prefs.edit().putString("lang", normalized).apply();
            WatchService.createChannels(MainActivity.this);
        }

        @JavascriptInterface
        public void startVoice() {
            runOnUiThread(() -> {
                String lang = WatchService.resolveLang(MainActivity.this);
                String bcp47 = "uk".equals(lang) ? "uk-UA" : ("ru".equals(lang) ? "ru-RU" : "en-US");
                String prompt = WatchService.localized(MainActivity.this).getString(R.string.voice_prompt);
                Intent i = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                i.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                i.putExtra(RecognizerIntent.EXTRA_LANGUAGE, bcp47);
                i.putExtra(RecognizerIntent.EXTRA_PROMPT, prompt);
                try {
                    startActivityForResult(i, REQ_VOICE);
                } catch (ActivityNotFoundException e) {
                    web.evaluateJavascript("window.onVoiceResult && window.onVoiceResult('')", null);
                }
            });
        }
    }
}
