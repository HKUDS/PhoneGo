package com.phoneagent.app.voice;

import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.provider.Settings;

/**
 * The microphone permission and the one place it can be changed after the
 * system stops asking. Requesting it is the activity's job (it owns the
 * permission result); this holds the checks both call sites share.
 */
public final class VoicePermissions {

    public static final String RECORD = android.Manifest.permission.RECORD_AUDIO;

    private VoicePermissions() {
    }

    public static boolean granted(Context context) {
        return context.checkSelfPermission(RECORD) == PackageManager.PERMISSION_GRANTED;
    }

    /** Open this app's page in the system settings, where the toggle lives. */
    public static void openAppSettings(Context context) {
        Intent intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.parse("package:" + context.getPackageName()));
        context.startActivity(intent);
    }
}
