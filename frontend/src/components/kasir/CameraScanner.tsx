import { Button, Stack, Text } from "@mantine/core";
import { useEffect, useRef, useState } from "react";

interface Props {
  onResult: (code: string) => void;
  onClose: () => void;
}

const READER_ID = "camera-reader";

// Cadangan jika scanner hardware bermasalah. Butuh izin kamera dan alamat HTTPS (atau localhost).
export function CameraScanner({ onResult, onClose }: Props) {
  const [error, setError] = useState<string | null>(null);
  const handled = useRef(false);

  useEffect(() => {
    let cancelled = false;
    let scanner: import("html5-qrcode").Html5Qrcode | null = null;
    let started = false;

    (async () => {
      try {
        const { Html5Qrcode, Html5QrcodeSupportedFormats } = await import("html5-qrcode");
        if (cancelled) return;
        scanner = new Html5Qrcode(READER_ID, {
          formatsToSupport: [Html5QrcodeSupportedFormats.CODE_128],
          useBarCodeDetectorIfSupported: true,
          verbose: false,
        });
        await scanner.start(
          { facingMode: "environment" },
          { fps: 10, qrbox: { width: 300, height: 120 } },
          (text) => {
            if (handled.current) return;
            handled.current = true; // satu hasil saja; kamera ditutup oleh pemanggil
            onResult(text);
          },
          () => undefined,
        );
        started = true;
        if (cancelled) await scanner.stop();
      } catch {
        if (!cancelled) setError("Kamera tidak dapat dibuka. Pastikan izin kamera diberikan dan aplikasi dibuka lewat alamat HTTPS.");
      }
    })();

    return () => {
      cancelled = true;
      if (scanner && started) {
        scanner
          .stop()
          .then(() => scanner?.clear())
          .catch(() => undefined);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <Stack gap="sm">
      <Text fw={600} size="lg">
        Arahkan kamera ke barcode kartu
      </Text>
      {error ? (
        <Text c="red.7" fw={500}>
          {error}
        </Text>
      ) : (
        <div id={READER_ID} style={{ width: "100%", minHeight: 200, background: "#000" }} />
      )}
      <Button variant="default" onClick={onClose}>
        Kembali ke scanner
      </Button>
    </Stack>
  );
}
