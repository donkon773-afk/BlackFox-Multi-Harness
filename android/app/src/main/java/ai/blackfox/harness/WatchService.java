package ai.blackfox.harness;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.os.Build;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.LocaleList;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * Следит за идущими ходами, пока приложение свёрнуто: WebView в фоне замораживается
 * и сам уведомление не покажет. Служба живёт только пока на хабе что-то работает.
 */
public class WatchService extends Service {
    private static final String WATCH_CHANNEL = "watch";
    static final String DONE_CHANNEL = "turns";
    private static final int ONGOING_ID = 1;
    private static final long POLL_MS = 4000;
    private static final int MAX_FAILS = 30;

    /** Пока приложение на экране, уведомления о конце хода не нужны. */
    static volatile boolean appVisible = true;

    private final Map<String, String> busy = new HashMap<>();
    private HandlerThread thread;
    private Handler handler;
    private volatile String url = "", token = "";
    private int idlePolls, fails;

    static String resolveLang(Context c) {
        String saved = c.getSharedPreferences("harness", MODE_PRIVATE).getString("lang", "");
        if ("en".equals(saved) || "uk".equals(saved) || "ru".equals(saved)) return saved;
        LocaleList sys = Resources.getSystem().getConfiguration().getLocales();
        String primary = sys.isEmpty() ? Locale.getDefault().getLanguage() : sys.get(0).getLanguage();
        String low = primary == null ? "" : primary.toLowerCase(Locale.ROOT);
        if (low.startsWith("uk")) return "uk";
        if (low.startsWith("ru")) return "ru";
        return "en";
    }

    static Context localized(Context c) {
        Locale loc = Locale.forLanguageTag(resolveLang(c));
        Configuration cfg = new Configuration(c.getResources().getConfiguration());
        cfg.setLocale(loc);
        cfg.setLocales(new LocaleList(loc));
        return c.createConfigurationContext(cfg);
    }

    static void createChannels(Context c) {
        Context loc = localized(c);
        NotificationManager nm = c.getSystemService(NotificationManager.class);
        NotificationChannel done = new NotificationChannel(DONE_CHANNEL,
                loc.getString(R.string.notif_channel_done_name),
                NotificationManager.IMPORTANCE_DEFAULT);
        done.setDescription(loc.getString(R.string.notif_channel_done_desc));
        nm.createNotificationChannel(done);
        NotificationChannel watch = new NotificationChannel(WATCH_CHANNEL,
                loc.getString(R.string.notif_channel_watch_name),
                NotificationManager.IMPORTANCE_LOW);
        watch.setDescription(loc.getString(R.string.notif_channel_watch_desc));
        nm.createNotificationChannel(watch);
    }

    @Override
    public void onCreate() {
        super.onCreate();
        createChannels(this);
        thread = new HandlerThread("watch");
        thread.start();
        handler = new Handler(thread.getLooper());
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        Notification n = ongoing(localized(this).getString(R.string.notif_agents_working));
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(ONGOING_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(ONGOING_ID, n);
        }
        if (intent != null) {
            url = intent.getStringExtra("url");
            token = intent.getStringExtra("token");
        }
        if (url == null || url.isEmpty()) {
            stopSelf();
            return START_NOT_STICKY;
        }
        idlePolls = 0;
        handler.removeCallbacks(poll);
        handler.post(poll);
        return START_NOT_STICKY;
    }

    private final Runnable poll = new Runnable() {
        @Override
        public void run() {
            try {
                JSONArray list = fetchBusy();
                fails = 0;
                Map<String, String> now = new HashMap<>();
                for (int i = 0; i < list.length(); i++) {
                    JSONObject o = list.getJSONObject(i);
                    now.put(o.getString("id"), o.getString("title"));
                }
                for (Map.Entry<String, String> e : busy.entrySet()) {
                    if (!now.containsKey(e.getKey()) && !appVisible) notifyDone(e.getKey(), e.getValue());
                }
                busy.clear();
                busy.putAll(now);
                // Два пустых опроса подряд: в режиме комнаты между ходами бывает пауза.
                idlePolls = now.isEmpty() ? idlePolls + 1 : 0;
                if (!now.isEmpty()) {
                    getSystemService(NotificationManager.class)
                            .notify(ONGOING_ID, ongoing(localized(WatchService.this).getString(R.string.notif_working_count, now.size())));
                }
            } catch (Exception e) {
                fails++;
            }
            if (idlePolls >= 2 || fails >= MAX_FAILS) {
                stopSelf();
                return;
            }
            handler.postDelayed(this, POLL_MS);
        }
    };

    private JSONArray fetchBusy() throws Exception {
        HttpURLConnection c = (HttpURLConnection) new URL(url + "/api/busy").openConnection();
        c.setConnectTimeout(5000);
        c.setReadTimeout(5000);
        c.setRequestProperty("X-Harness-Token", token);
        try (BufferedReader r = new BufferedReader(
                new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8))) {
            StringBuilder sb = new StringBuilder();
            String line;
            while ((line = r.readLine()) != null) sb.append(line);
            return new JSONObject(sb.toString()).getJSONArray("busy");
        } finally {
            c.disconnect();
        }
    }

    private PendingIntent openApp(String id) {
        Intent i = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (id != null) i.putExtra("open", id);
        return PendingIntent.getActivity(this, id == null ? 0 : id.hashCode(), i,
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private Notification ongoing(String text) {
        return new Notification.Builder(this, WATCH_CHANNEL)
                .setSmallIcon(R.drawable.ic_fg)
                .setContentTitle(getString(R.string.app_name))
                .setContentText(text)
                .setContentIntent(openApp(null))
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .build();
    }

    private void notifyDone(String id, String title) {
        Notification n = new Notification.Builder(this, DONE_CHANNEL)
                .setSmallIcon(R.drawable.ic_fg)
                .setContentTitle(localized(this).getString(R.string.notif_turn_done))
                .setContentText(title)
                .setContentIntent(openApp(id))
                .setAutoCancel(true)
                .build();
        getSystemService(NotificationManager.class).notify(id.hashCode(), n);
    }

    /** Android 15+ ограничивает dataSync по времени: по сигналу обязаны остановиться. */
    @Override
    public void onTimeout(int startId, int fgsType) {
        stopSelf();
    }

    @Override
    public void onDestroy() {
        thread.quitSafely();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
