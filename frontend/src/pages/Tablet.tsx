import { Alert, Button, Center, Group, Modal, Stack, Text, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { CameraScanner } from "../components/kasir/CameraScanner";
import { SignatureForm } from "../components/tablet/SignatureForm";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import { POLL_MS, type QueueItem } from "../lib/tabletApi";
import { useKeepAwake } from "../lib/useKeepAwake";
import { playSound } from "../lib/sound";

const STATE_KEY = ["tablet", "state"];

type TabletState = { mode: "scan" } | { mode: "sign"; participant: QueueItem };

export function Tablet() {
  useKeepAwake();
  const { logout } = useAuth();
  const queryClient = useQueryClient();
  const [camera, setCamera] = useState(false);
  const [scanError, setScanError] = useState<string | null>(null);
  const [signError, setSignError] = useState<string | null>(null);
  const previousId = useRef<number | null>(null);
  const signedIds = useRef<Set<number>>(new Set());

  const state = useQuery({
    queryKey: STATE_KEY,
    queryFn: async () => (await api.get<TabletState>("/tablet/state/")).data,
    refetchInterval: POLL_MS,
    retry: false,
  });
  const current = state.data?.mode === "sign" ? state.data.participant : null;

  // Giliran hilang tanpa tanda tangan = transaksi dibatalkan, diubah, atau kedaluwarsa
  useEffect(() => {
    if (!state.data) return;
    const previous = previousId.current;
    if (previous !== null && previous !== current?.id && !signedIds.current.has(previous)) {
      notifications.show({ color: "yellow", message: "Transaksi dibatalkan atau diubah oleh petugas." });
    }
    previousId.current = current?.id ?? null;
    setSignError(null);
    if (current) setCamera(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id]);

  const scan = useMutation({
    mutationFn: async (code: string) => (await api.post<{ name: string; status: string; shown: boolean }>("/tablet/scan/", { code })).data,
    onMutate: () => setScanError(null),
    onSuccess: ({ name, status, shown }) => {
      const message =
        status === "selesai"
          ? `${name}, box makan Anda tercatat. Selamat makan.`
          : status !== "menunggu_ttd"
            ? `${name}, Anda masuk antrean.`
            : shown
              ? `${name}, silakan tanda tangan untuk box makan Anda.`
              : `${name}, box makan Anda tercatat. Menunggu giliran tanda tangan.`;
      playSound("success");
      notifications.show({ color: "green", message, autoClose: 5000 });
      queryClient.invalidateQueries({ queryKey: STATE_KEY });
    },
    onError: (err) => {
      playSound("error");
      setScanError(errorMessage(err));
    },
  });

  // Scanner HID mengetik kode lalu menekan Enter; ditangkap di seluruh halaman tanpa perlu fokus input
  const canScan = !scan.isPending;
  const submitScan = scan.mutate;
  useEffect(() => {
    if (!canScan) return;
    let buffer = "";
    let last = 0;
    const onKey = (e: KeyboardEvent) => {
      const t = e.target;
      if (t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement) return;
      if (e.timeStamp - last > 100) buffer = "";
      last = e.timeStamp;
      if (e.key === "Enter") {
        const code = buffer.trim();
        buffer = "";
        if (code) {
          e.preventDefault();
          submitScan(code);
        }
      } else if (e.key.length === 1) buffer += e.key;
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [canScan, submitScan]);

  const sign = useMutation({
    mutationFn: async (v: { id: number; signature: string }) => api.post(`/tablet/participants/${v.id}/sign/`, { signature: v.signature }),
    onSuccess: (_, v) => {
      signedIds.current.add(v.id);
      notifications.show({ color: "green", message: "Tanda tangan tersimpan. Terima kasih." });
      queryClient.invalidateQueries({ queryKey: STATE_KEY });
    },
    onError: (err) => {
      setSignError(errorMessage(err));
      queryClient.invalidateQueries({ queryKey: STATE_KEY });
    },
  });

  return (
    <div style={{ minHeight: "100dvh", padding: 24, display: "flex", flexDirection: "column", gap: 16 }}>
      {state.isError && (
        <Alert color="red" variant="light" title="Koneksi terputus">
          Mencoba menyambung kembali. Jika berlanjut, hubungi petugas.
        </Alert>
      )}

      {!current ? (
        <Center style={{ flex: 1 }}>
          <Stack align="center" gap="md">
            <Title order={1} fz={48} ta="center">
              Silakan scan kartu
            </Title>
            <Text size="xl" c="dimmed" ta="center">
              Dekatkan kartu ke scanner, atau gunakan kamera.
            </Text>
            {scanError && (
              <Text size="xl" c="red.7" fw={600} ta="center">
                {scanError}
              </Text>
            )}
            <Button
              size="xl"
              loading={scan.isPending}
              onClick={(e) => {
                e.currentTarget.blur(); // agar Enter dari scanner tidak menekan tombol ini lagi
                setScanError(null);
                setCamera(true);
              }}
            >
              Scan dengan kamera
            </Button>
          </Stack>
        </Center>
      ) : (
        <div style={{ flex: 1 }}>
          <SignatureForm
            key={current.id}
            person={current}
            queueCount={0}
            submitting={sign.isPending}
            error={signError}
            onSubmit={(signature) => {
              setSignError(null);
              sign.mutate({ id: current.id, signature });
            }}
          />
        </div>
      )}

      <Modal opened={camera} onClose={() => setCamera(false)} title="Scan kartu" centered size="lg" transitionProps={{ duration: 0 }} returnFocus={false}>
        <CameraScanner
          facing="user"
          closeLabel="Tutup"
          onClose={() => setCamera(false)}
          onResult={(code) => {
            setCamera(false);
            scan.mutate(code);
          }}
        />
      </Modal>

      <Group justify="flex-end">
        <Button variant="subtle" color="gray" size="sm" onClick={logout}>
          Keluar
        </Button>
      </Group>
    </div>
  );
}