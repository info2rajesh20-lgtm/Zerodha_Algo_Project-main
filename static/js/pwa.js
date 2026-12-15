(function () {
  if (!("serviceWorker" in navigator)) {
    return;
  }

  window.addEventListener("load", function () {
    navigator.serviceWorker.register("/service-worker.js").catch(function (error) {
      console.warn("Service worker registration failed:", error);
    });
  });

  let deferredPrompt = null;
  const installBanner = document.getElementById("pwa-install-banner");
  const installButton = document.getElementById("pwa-install-button");
  const closeButton = document.getElementById("pwa-install-close");

  window.addEventListener("beforeinstallprompt", function (event) {
    event.preventDefault();
    deferredPrompt = event;

    if (installBanner) {
      installBanner.hidden = false;
    }
  });

  if (installButton) {
    installButton.addEventListener("click", async function () {
      if (!deferredPrompt) {
        return;
      }

      deferredPrompt.prompt();
      await deferredPrompt.userChoice;
      deferredPrompt = null;

      if (installBanner) {
        installBanner.hidden = true;
      }
    });
  }

  if (closeButton) {
    closeButton.addEventListener("click", function () {
      if (installBanner) {
        installBanner.hidden = true;
      }
    });
  }

  window.addEventListener("appinstalled", function () {
    deferredPrompt = null;
    if (installBanner) {
      installBanner.hidden = true;
    }
  });
})();
