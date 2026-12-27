// The engines of the two webviews the app ships in.

import { devices } from "@playwright/test";

/** WebView2, on Windows. */
export const chromium = {
  ...devices["Desktop Chrome"],
  launchOptions: {
    // Chromium asks the user before a page may call a loopback address. The
    // shell's webview does not, so neither does the test browser.
    args: ["--disable-features=LocalNetworkAccessChecks,LocalNetworkAccessChecksWebSockets"],
  },
};

/** WKWebView, on a Mac. */
export const webkit = devices["Desktop Safari"];
