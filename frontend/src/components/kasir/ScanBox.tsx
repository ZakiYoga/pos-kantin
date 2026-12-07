import { Button, Stack, Text, TextInput } from "@mantine/core";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { CameraScanner } from "./CameraScanner";

interface Props {
  title: string;
  loading: boolean;
  error: string | null;
  onScan: (code: string) => void;
  onCancel: () => void;
}

// Scanner HID bertindak seperti keyboard: mengetik kode lalu menekan Enter.
export function ScanBox({ title, loading, error, onScan, onCancel }: Props) {
  const ref = useRef<HTMLInputElement>(null);
  const [value, setValue] = useState("");
  const [camera, setCamera] = useState(false);

  // Fokus otomatis saat dibuka dan kembali setelah setiap scan atau error
  useEffect(() => {
    if (!loading && !camera) ref.current?.focus();
  }, [loading, error, camera]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const code = value.trim();
    setValue("");
    if (code) onScan(code);
  };

  if (camera) {
    return (
      <CameraScanner
        onClose={() => setCamera(false)}
        onResult={(code) => {
          setCamera(false);
          onScan(code);
        }}
      />
    );
  }

  return (
    <form onSubmit={submit}>
      <Stack gap="sm">
        <Text fw={600} size="lg">
          {title}
        </Text>
        <TextInput
          ref={ref}
          size="lg"
          placeholder="Arahkan scanner ke barcode kartu"
          value={value}
          onChange={(e) => setValue(e.currentTarget.value)}
          disabled={loading}
          autoComplete="off"
          autoCapitalize="off"
          autoCorrect="off"
          spellCheck={false}
          // Tanpa keyboard layar: input diisi oleh scanner hardware
          inputMode="none"
          // Fokus yang hilang (mis. sentuhan di area kosong) dikembalikan agar scan berikutnya tidak terlewat
          onBlur={(e) => {
            if (!e.relatedTarget) setTimeout(() => ref.current?.focus(), 0);
          }}
          autoFocus
        />
        {error && (
          <Text c="red.7" fw={500}>
            {error}
          </Text>
        )}
        <Button variant="default" onClick={() => setCamera(true)} disabled={loading}>
          Pakai kamera
        </Button>
        <Button variant="subtle" color="gray" onClick={onCancel}>
          Batal
        </Button>
      </Stack>
    </form>
  );
}
