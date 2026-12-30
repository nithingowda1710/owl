# Keep JavaScript interface methods callable from WebView
-keepclassmembers class app.owl.music.MainActivity$OwlBridge {
    @android.webkit.JavascriptInterface <methods>;
}
