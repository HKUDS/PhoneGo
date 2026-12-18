package com.phoneagent.app.voice;

import android.content.Context;
import android.content.Intent;
import android.content.pm.ResolveInfo;
import android.net.Uri;
import android.provider.Settings;
import android.speech.RecognitionService;

import java.util.List;

/**
 * The phone's speech recognition service, as the system settings see it.
 *
 * Android's SpeechRecognizer only uses the service chosen in Settings (the
 * `voice_recognition_service` secure setting); on a phone where none is chosen
 * it fails with "no selected voice recognition service". Reading the setting
 * lets the app tell that apart from a transient failure and point at the right
 * screen, instead of saying "not available" for good.
 */
public final class VoiceServices {

    private static final String SETTING = "voice_recognition_service";

    private VoiceServices() {
    }

    /** The component string ("pkg/.Service") chosen in Settings, or "". */
    public static String selected(Context context) {
        try {
            String value = Settings.Secure.getString(context.getContentResolver(), SETTING);
            return value == null ? "" : value.trim();
        } catch (Exception ignored) {
            return "";
        }
    }

    /** True when no speech recognition service has been chosen in Settings. */
    public static boolean missing(Context context) {
        return selected(context).isEmpty();
    }

    /** The package of the chosen service, or of the only/first one that answers, or "". */
    public static String packageOf(Context context) {
        String component = selected(context);
        if (!component.isEmpty()) {
            int slash = component.indexOf('/');
            return slash > 0 ? component.substring(0, slash) : component;
        }
        try {
            List<ResolveInfo> services = context.getPackageManager()
                    .queryIntentServices(new Intent(RecognitionService.SERVICE_INTERFACE), 0);
            if (services != null) {
                for (ResolveInfo info : services) {
                    if (info != null && info.serviceInfo != null
                            && info.serviceInfo.packageName != null) {
                        return info.serviceInfo.packageName;
                    }
                }
            }
        } catch (Exception ignored) {
            // no list; the caller falls back to the settings screen
        }
        return "";
    }

    /** Open the system screen where the recognition service is chosen. */
    public static void openInputSettings(Context context) {
        context.startActivity(new Intent(Settings.ACTION_VOICE_INPUT_SETTINGS));
    }

    /** Open one app's page in Settings (its permissions live there). */
    public static void openAppDetails(Context context, String pkg) {
        context.startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.parse("package:" + pkg)));
    }
}
