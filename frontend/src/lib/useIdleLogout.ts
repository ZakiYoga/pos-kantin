import { useEffect } from "react";

// Keluar otomatis jika tidak ada sentuhan/keyboard/scan selama `minutes` menit. 0 = nonaktif.
// Pengecekan berkala (bukan satu timer panjang) agar tetap akurat setelah tablet tertidur.
export function useIdleLogout(minutes: number, onTimeout: () => void) {
  useEffect(() => {
    if (!minutes || minutes <= 0) return;
    const limit = minutes * 60_000;
    let last = Date.now();
    const touch = () => {
      last = Date.now();
    };
    const events = ["pointerdown", "keydown", "wheel"] as const;
    events.forEach((e) => window.addEventListener(e, touch, { passive: true }));
    const timer = window.setInterval(() => {
      if (Date.now() - last >= limit) onTimeout();
    }, 15_000);
    return () => {
      events.forEach((e) => window.removeEventListener(e, touch));
      window.clearInterval(timer);
    };
  }, [minutes, onTimeout]);
}
