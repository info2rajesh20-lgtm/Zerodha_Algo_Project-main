import type { CapacitorConfig } from "@capacitor/cli";

const defaultAppUrl = "https://liked-means-relate-intranet.trycloudflare.com";
const appUrl = process.env.MOBILE_APP_URL || defaultAppUrl;

let appHost = "liked-means-relate-intranet.trycloudflare.com";
try {
  appHost = new URL(appUrl).host;
} catch {
  appHost = new URL(defaultAppUrl).host;
}

const config: CapacitorConfig = {
  appId: "com.zerodhatrading.agent",
  appName: "stockanalyzer",
  webDir: "www",
  bundledWebRuntime: false,
  server: {
    url: appUrl,
    cleartext: appUrl.startsWith("http://"),
    allowNavigation: [appHost]
  }
};

export default config;
