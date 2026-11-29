package org.un5.narutonetplay;

import android.app.Activity;
import android.graphics.Insets;
import android.graphics.Rect;
import android.os.Build;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowMetrics;

/** Reports only the system bars that overlap SDL's drawing surface. */
public final class SafeArea {
    private SafeArea() {}

    public interface Listener {
        void onInsets(int left, int top, int right, int bottom, int width, int height);
    }

    public static void attach(Activity activity, View surface, Listener listener) {
        if (Build.VERSION.SDK_INT < 30 || surface == null) {
            return;
        }
        surface.setOnApplyWindowInsetsListener((view, insets) -> {
            view.post(() -> report(activity, view, listener));
            return insets;
        });
        surface.addOnLayoutChangeListener((view, l, t, r, b, oldL, oldT, oldR, oldB) ->
                report(activity, view, listener));
        surface.requestApplyInsets();
        surface.post(() -> report(activity, surface, listener));
    }

    private static void report(Activity activity, View surface, Listener listener) {
        int width = surface.getWidth(), height = surface.getHeight();
        if (!surface.isAttachedToWindow() || width <= 0 || height <= 0) {
            return;
        }
        WindowMetrics metrics = activity.getWindowManager().getCurrentWindowMetrics();
        Rect bounds = metrics.getBounds();
        Insets bars = metrics.getWindowInsets().getInsets(
                WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
        int[] origin = new int[2];
        surface.getLocationOnScreen(origin);
        listener.onInsets(
                overlap(origin[0], width, bounds.left + bars.left, bounds.right - bars.right, false),
                overlap(origin[1], height, bounds.top + bars.top, bounds.bottom - bars.bottom, false),
                overlap(origin[0], width, bounds.left + bars.left, bounds.right - bars.right, true),
                overlap(origin[1], height, bounds.top + bars.top, bounds.bottom - bars.bottom, true),
                width, height);
    }

    static int overlap(int origin, int size, int safeStart, int safeEnd, boolean trailing) {
        return Math.min(size, Math.max(0, trailing ? origin + size - safeEnd : safeStart - origin));
    }
}
