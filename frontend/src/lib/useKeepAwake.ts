import NoSleep from "nosleep.js";
import { useEffect } from "react";

// Cegah layar tablet mati. Memakai Screen Wake Lock API; jika tidak tersedia (mis. alamat http biasa
// di jaringan kantor, karena API ini butuh HTTPS) memakai cadangan NoSleep yang aktif pada sentuhan pertama.
export function useKeepAwake() {
  useEffect(() => {
    let lock: WakeLockSentinel | null = null;
    let noSleep: NoSleep | null = null;
    let disposed = false;

    const requestLock = async () => {
      if (!("wakeLock" in navigator) || disposed) return false;
      try {
        lock = await navigator.wakeLock.request("screen");
        lock.addEventListener("release", () => (lock = null));
        return true;
      } catch {
        return false; // ditolak (mis. baterai hemat): coba cadangan
      }
    };

    const enableFallback = () => {
      if (disposed || noSleep) return;
      noSleep = new NoSleep();
      noSleep.enable().catch(() => (noSleep = null));
    };

    // Wake lock dilepas browser saat tab disembunyikan; ambil lagi saat kembali
    const onVisible = () => {
      if (document.visibilityState === "visible" && !lock && !noSleep) void requestLock();
    };

    void requestLock().then((ok) => {
      if (!ok && !disposed) document.addEventListener("pointerdown", enableFallback, { once: true });
    });
    document.addEventListener("visibilitychange", onVisible);

    return () => {
      disposed = true;
      document.removeEventListener("pointerdown", enableFallback);
      document.removeEventListener("visibilitychange", onVisible);
      void lock?.release();
      noSleep?.disable();
    };
  }, []);
}
