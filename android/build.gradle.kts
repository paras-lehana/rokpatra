import javax.inject.Inject

// The Android plugin compiles Kotlin by itself; this only picks the Kotlin version.
buildscript {
    dependencies { classpath("org.jetbrains.kotlin:kotlin-gradle-plugin:2.3.21") }
}

plugins {
    id("com.android.application") version "9.3.1"
}

// -PbuildRoot=<folder> puts all build output somewhere else.
providers.gradleProperty("buildRoot").orNull?.let { layout.buildDirectory = file(it) }

android {
    namespace = "in.lehana.rokpatra"
    compileSdk = 36
    defaultConfig {
        applicationId = "in.lehana.rokpatra"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
    }
}

/** Puts the current ../app folder inside the APK. */
abstract class CopyAppFolder : DefaultTask() {
    @get:InputFiles
    @get:PathSensitive(PathSensitivity.RELATIVE)
    abstract val app: ConfigurableFileTree

    @get:OutputDirectory
    abstract val assets: DirectoryProperty

    @get:Inject
    abstract val files: FileSystemOperations

    @TaskAction
    fun copy() {
        for (needed in listOf("index.html", "registry.json")) {
            check(app.dir.resolve(needed).length() > 0) { "app/$needed is missing or empty. Run: node app/build.mjs" }
        }
        files.sync {
            from(app)
            into(assets.dir("app"))
        }
    }
}

val copyAppFolder = tasks.register<CopyAppFolder>("copyAppFolder") {
    app.setDir("../app")
    app.exclude("**/*.mjs", "**/*.md", "**/*.test.*", "**/tests/**")
    // The files already sit in the APK. A service worker would only keep old copies after an update.
    app.exclude("sw.js", "precache.js")
}

androidComponents {
    onVariants { it.sources.assets?.addGeneratedSourceDirectory(copyAppFolder, CopyAppFolder::assets) }
}
