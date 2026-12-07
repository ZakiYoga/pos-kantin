import { Alert, Button, Center, Group, Stack, Text, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { SignatureForm } from "../components/tablet/SignatureForm";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import { POLL_MS, type QueueItem } from "../lib/tabletApi";
import { useKeepAwake } from "../lib/useKeepAwake";

const QUEUE_KEY = ["tablet", "queue"];

export function Tablet() {
  useKeepAwake();
  const { logout } = useAuth();
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const headId = useRef<number | null>(null);
  const signedIds = useRef<Set<number>>(new Set());

  // Polling 1,5 detik (bukan WebSocket). Berhenti sendiri saat tab tidak aktif; data terakhir tetap tampil saat koneksi putus.
  const queue = useQuery({
    queryKey: QUEUE_KEY,
    queryFn: async () => (await api.get<{ results: QueueItem[] }>("/tablet/queue/")).data.results,
    refetchInterval: POLL_MS,
    retry: false,
  });

  const items = queue.data ?? [];
  const current = items[0] ?? null;

  // Giliran hilang tanpa kita tanda tangan = transaksi dibatalkan/kedaluwarsa
  useEffect(() => {
    const previous = headId.current;
    if (queue.data && previous !== null && !items.some((i) => i.id === previous) && !signedIds.current.has(previous)) {
      notifications.show({ color: "yellow", message: "Transaksi dibatalkan oleh petugas. Layar kembali ke antrean." });
    }
    if (queue.data) headId.current = current?.id ?? null;
    setError(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id]);

  const sign = useMutation({
    mutationFn: async (v: { id: number; signature: string }) => api.post(`/tablet/participants/${v.id}/sign/`, { signature: v.signature }),
    onSuccess: (_, v) => {
      signedIds.current.add(v.id);
      notifications.show({ color: "green", message: "Tanda tangan tersimpan. Terima kasih." });
      queryClient.invalidateQueries({ queryKey: QUEUE_KEY });
    },
    onError: (err) => {
      setError(errorMessage(err));
      queryClient.invalidateQueries({ queryKey: QUEUE_KEY });
    },
  });

  return (
    <div style={{ minHeight: "100dvh", padding: 24, display: "flex", flexDirection: "column", gap: 16 }}>
      {queue.isError && (
        <Alert color="red" variant="light" title="Koneksi terputus">
          Mencoba menyambung kembali. Jika berlanjut, hubungi petugas.
        </Alert>
      )}

      {!current ? (
        <Center style={{ flex: 1 }}>
          <Stack align="center" gap="xs">
            <Title order={1} fz={48} ta="center">
              Silakan scan barcode
            </Title>
            <Text size="xl" c="dimmed" ta="center">
              Layar tanda tangan akan muncul setelah kartu Anda dipindai.
            </Text>
          </Stack>
        </Center>
      ) : (
        <div style={{ flex: 1 }}>
          <SignatureForm
            person={current}
            queueCount={items.length - 1}
            submitting={sign.isPending}
            error={error}
            onSubmit={(signature) => {
              setError(null);
              sign.mutate({ id: current.id, signature });
            }}
          />
        </div>
      )}

      <Group justify="flex-end">
        <Button variant="subtle" color="gray" size="sm" onClick={logout}>
          Keluar
        </Button>
      </Group>
    </div>
  );
}
