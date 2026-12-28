package org.un5.narutonetplay;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.IBinder;

/** Keep the activity's matchmaking worker in the same foreground process.
 * The ticket and the Discord session stay in Python, never in an Intent.
 */
public final class RankedSearchService extends Service {
    private static final String CHANNEL = "un6_search";
    private static final int ID = 6141;

    public static void begin(Context context, String message) {
        context.startForegroundService(new Intent(context, RankedSearchService.class)
                .putExtra("message", message));
    }

    public static void end(Context context) {
        context.stopService(new Intent(context, RankedSearchService.class));
    }

    @Override public IBinder onBind(Intent intent) { return null; }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(
                CHANNEL, "Camino Ninja · UN6", NotificationManager.IMPORTANCE_LOW));
        Intent open = getPackageManager().getLaunchIntentForPackage(getPackageName());
        open.addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pending = PendingIntent.getActivity(this, ID, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(getApplicationInfo().icon)
                .setContentTitle("Camino Ninja · UN6")
                .setContentText(intent.getStringExtra("message"))
                .setContentIntent(pending).setOngoing(true).build();
        startForeground(ID, notification);
        return START_NOT_STICKY;
    }

    @Override public void onTimeout(int startId, int type) {
        stopSelf(startId);
    }
}
