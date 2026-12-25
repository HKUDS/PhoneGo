import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("com.chaquo.python")
}

android {
    namespace = "com.phoneagent.app"
    compileSdk = 34

    // arm64 only, on purpose: the virtual-display helper and the Python runtime
// are built for it, so a Chromebook cannot run this app. Lint's ChromeOS ABI
// warning is about that gap, not about a mistake.
lint {
    disable += "ChromeOsAbiSupport"
}

defaultConfig {
        applicationId = "com.phoneagent.app"
        minSdk = 34
        targetSdk = 34
        versionCode = 14
        versionName = "0.4.10"

        ndk {
            abiFilters += listOf("arm64-v8a")
        }
    }
    // A release APK is what a person can install from a download link: the
    // debug one is signed by a per-machine key and flagged debuggable. The
    // keystore and its password live in android-app/keystore.properties,
    // which is not in the repository (see README for how to make your own).
    signingConfigs {
        create("release") {
            val props = rootProject.file("keystore.properties")
            if (props.exists()) {
                val values = Properties().apply {
                    props.inputStream().use { load(it) }
                }
                storeFile = rootProject.file(values.getProperty("storeFile", "phonego-release.jks"))
                storePassword = values.getProperty("storePassword")
                keyAlias = values.getProperty("keyAlias", "phonego")
                keyPassword = values.getProperty("keyPassword")
            }
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("release")
        }
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

// `app/src/main/python/phoneagent` is a copy of ../../phoneagent, refreshed by
// sync-python.sh before each build (Chaquopy has no Kotlin-DSL source-dir API).

chaquopy {
    defaultConfig {
        // Do not hardcode a path here: whoever clones the repo has their own
        // python. local.properties (not in git) can point at one, and the
        // environment variable is the fallback.
        val localPython = rootProject.file("local.properties").let { props ->
            if (props.exists()) {
                Properties().apply { props.inputStream().use { load(it) } }
                    .getProperty("python.path")
            } else {
                null
            }
        }
        buildPython(localPython ?: System.getenv("BUILD_PYTHON") ?: "python3")
        pip {
            // Pinned to the versions resolved in 0.4.9. Chaquopy's index is not
            // a lockfile: an unchanged app could silently be built against new
            // Python packages. Bumping these needs a build + phone smoke test.
            install("requests==2.32.4")
            // urllib3 is pinned too: 2.8.0 -- the fix version named in the #15
            // review -- is not in Chaquopy's index, and pinning it fails the
            // build (see the reply on #15). 2.2.3 is what the current index has.
            install("urllib3==2.2.3")
            install("PyYAML==6.0.3")
            install("spake2==0.9")        // IRTF SPAKE2 (pure Python) for ADB pairing
            install("cryptography==3.4.8")  // AES-GCM / TLS primitives
        }
    }
}

dependencies {
    // Java unit tests for the hold-to-talk state machine and stop words. They
    // need no device: TalkState only takes timestamps and callbacks.
    testImplementation("junit:junit:4.13.2")
    // Document-start JavaScript: the only reliable moment to wrap fetch/XHR,
    // before the page's own scripts run. onPageStarted is too late for a page
    // that fetches during parse (measured on Baidu search results).
    implementation("androidx.webkit:webkit:1.11.0")
}
