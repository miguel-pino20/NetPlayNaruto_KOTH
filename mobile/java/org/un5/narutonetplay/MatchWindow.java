package org.un5.narutonetplay;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Build;
import android.util.Log;

import java.util.UUID;

/** The service runs in another process. Only the launching activity owns the game window. */
public final class MatchWindow extends BroadcastReceiver {
    private static final String END = "org.un5.narutonetplay.END_MATCH";
    private static int nextRequest = 5815;
    private final int request;
    private static MatchWindow current;
    private final Activity owner;
    private final String id = UUID.randomUUID().toString();
    private boolean launched;

    private MatchWindow(Activity owner) {
        this.owner = owner;
        request = nextRequest++;
        if (nextRequest > 32767) nextRequest = 5815;
    }

    public static synchronized String prepare(Activity owner) {
        if (current != null) current.detach();
        MatchWindow window = new MatchWindow(owner);
        IntentFilter filter = new IntentFilter(END);
        if (Build.VERSION.SDK_INT >= 33) {
            owner.registerReceiver(window, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            owner.registerReceiver(window, filter);
        }
        current = window;
        return window.id;
    }

    public static synchronized void open(String id, Intent game) {
        if (current == null || !current.id.equals(id) || current.launched) return;
        current.owner.startActivityForResult(game, current.request);
        current.launched = true;
    }

    public static synchronized void cancel(String id) {
        if (current != null && current.id.equals(id)) current.detach();
    }

    private void detach() {
        current = null;
        try {
            owner.unregisterReceiver(this);
        } catch (IllegalArgumentException ignored) {
            // Activity already destroyed.
        }
    }

    public static void complete(Context service, String id) {
        service.sendBroadcast(new Intent(END).setPackage(service.getPackageName())
                .putExtra("session", id).addFlags(Intent.FLAG_RECEIVER_FOREGROUND));
    }

    @Override public void onReceive(Context context, Intent intent) {
        synchronized (MatchWindow.class) {
            if (current != this || !id.equals(intent.getStringExtra("session"))) return;
            detach();
            if (launched && !owner.isDestroyed()) {
                owner.finishActivity(request);
                Log.i("MatchWindow", "Requested finish of the Netplay game activity");
            }
        }
    }
}
