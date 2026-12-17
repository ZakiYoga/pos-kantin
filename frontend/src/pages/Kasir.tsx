import { Alert, Button, Center, Divider, Group, Loader, Paper, Select, Stack, Text, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { MenuGrid } from "../components/kasir/MenuGrid";
import { ScanBox } from "../components/kasir/ScanBox";
import { SigningDialog } from "../components/kasir/SigningDialog";
import { api, errorMessage } from "../lib/api";
import { rupiah } from "../lib/format";
import { calculate, type Queue, type ScanResult, type TransactionDetail } from "../lib/kasirApi";
import type { MenuItem } from "../lib/menuApi";
import { useKeepAwake } from "../lib/useKeepAwake";
import { playSound } from "../lib/sound";

const names = (t: TransactionDetail) => t.participants.map((p) => p.name).join(" & ");
const time = (iso: string) => new Date(iso).toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" });

function Figure({ label, value, big }: { label: string; value: string; big?: boolean }) {
  return (
    <Group justify="space-between" align="baseline" wrap="nowrap">
      <Text size={big ? "lg" : "md"} fw={big ? 600 : 400} c={big ? undefined : "dimmed"}>
        {label}
      </Text>
      <Text fw={700} fz={big ? 30 : 22} style={{ whiteSpace: "nowrap" }}>
        {value}
      </Text>
    </Group>
  );
}

export function Kasir() {
  useKeepAwake();
  const queryClient = useQueryClient();
  const [quantities, setQuantities] = useState<Record<number, number>>({});
  const [selectedId, setSelectedId] = useState<number | null>(null); // draft yang sedang dihitung
  const [direct, setDirect] = useState(false); // pembelian langsung (tanpa kartu)
  const [buyer, setBuyer] = useState<"karyawan" | "tamu" | null>(null);
  const [signingId, setSigningId] = useState<number | null>(null);
  const [cancelling, setCancelling] = useState<TransactionDetail | null>(null);
  const [scanning, setScanning] = useState(true);
  const [scanError, setScanError] = useState<string | null>(null);


  const menu = useQuery({
    queryKey: ["menu", "active"],
    queryFn: async () => (await api.get<MenuItem[]>("/menu/", { params: { is_active: true } })).data,
    refetchOnMount: "always",
  });

  const config = useQuery({
    queryKey: ["kasir", "config"],
    queryFn: async () => (await api.get<{ single_tablet_mode: boolean; require_signature: boolean }>("/transactions/config/")).data,
    refetchOnMount: "always",
    refetchInterval: 5000,
  });
  const singleMode = config.data?.single_tablet_mode ?? false;
  const needSign = config.data?.require_signature ?? true;

  const queue = useQuery({
    queryKey: ["kasir", "queue"],
    queryFn: async () => (await api.get<Queue>("/transactions/queue/")).data,
    refetchInterval: 3000,
  });
  const drafts = queue.data?.drafts ?? [];
  const shown = queue.data?.shown ?? null;
  const waiting = [...(shown ? [shown] : []), ...(queue.data?.waiting ?? [])];
  const selected = drafts.find((t) => t.id === selectedId) ?? null;

  // Transaksi yang layar tanda tangannya sedang dibuka (mode satu tablet)
  const signing = useQuery({
    queryKey: ["transaction", signingId],
    queryFn: async () => (await api.get<TransactionDetail>(`/transactions/${signingId}/`)).data,
    enabled: signingId !== null,
    refetchInterval: (q) => (q.state.data?.status === "menunggu_ttd" ? 2000 : false),
  });

  // Reset signingId setelah transaksi tidak lagi menunggu tanda tangan
  useEffect(() => {
    const s = signing.data?.status;
    if (s && s !== "menunggu_ttd") {
      if (s === "batal") notifications.show({ color: "yellow", message: "Transaksi dibatalkan atau kedaluwarsa." });
      setSigningId(null);
    }
  }, [signing.data?.status]);

  const refreshQueue = () => queryClient.invalidateQueries({ queryKey: ["kasir", "queue"] });
  const failed = (title: string) => (err: unknown) => {
    notifications.show({ color: "red", title, message: errorMessage(err) });
    void refreshQueue();
  };

  const backToQueue = () => {
    setSelectedId(null);
    setDirect(false);
    setBuyer(null);
    setQuantities({});
    setScanError(null);
  };

  const select = (t: TransactionDetail) => {
    setSelectedId(t.id);
    setQuantities(Object.fromEntries(t.items.map((i) => [i.menu, i.qty])));
  };

  const scan = useMutation({
    mutationFn: async (code: string) => (await api.post<ScanResult>("/transactions/scan/", { code })).data,
    onSuccess: ({ kind, created, employee, transaction }) => {
      setScanError(null);
      if (kind === "tambahan") {
        playSound("error");
        setScanError(`Kuota makan ${employee.name} hari ini sudah diklaim.`);
      } else if (created) {
        playSound("success");
        if (singleMode && transaction.status === "menunggu_ttd") {
          queryClient.setQueryData(["transaction", transaction.id], transaction);
          setSigningId(transaction.id);
        }
        const message = !employee.is_box_shift
          ? `${employee.name} masuk antrean.`
          : transaction.status === "selesai"
            ? `Box makan ${employee.name} tercatat.`
            : singleMode
              ? `Box makan ${employee.name} tercatat. Silakan tanda tangan.`
              : transaction.tablet_shown
                ? `Box makan ${employee.name} tercatat. Silakan tanda tangan di tablet.`
                : `Box makan ${employee.name} tercatat. Menunggu giliran tanda tangan.`;
        notifications.show({ color: "green", message });
      } else {
        playSound("error");
        const where = transaction.status === "draft" ? "sudah ada di antrean" : "sedang menunggu tanda tangan";
        setScanError(`${employee.name} ${where}.`);
      }
      void refreshQueue();
    },
    onError: (err) => {
      playSound("error");
      setScanError(errorMessage(err));
    },
  });

  const orderItems = () =>
    Object.entries(quantities)
      .filter(([, qty]) => qty > 0)
      .map(([id, qty]) => ({ menu: Number(id), qty }));

  const send = useMutation({
    mutationFn: async (id: number) => {
      await api.put(`/transactions/${id}/items/`, { items: orderItems() });
      return (await api.post<TransactionDetail>(`/transactions/${id}/send/`, { show: !singleMode })).data;
    },
    onSuccess: (t) => {
      backToQueue();
      if (t.status === "selesai") {
        notifications.show({ color: "green", message: "Transaksi selesai." });
      } else if (singleMode) {
        queryClient.setQueryData(["transaction", t.id], t);
        setSigningId(t.id);
      }
      void refreshQueue();
    },
    onError: failed("Transaksi gagal"),
  });

  const purchase = useMutation({
    mutationFn: () => api.post("/transactions/non-karyawan/", { items: orderItems(), buyer_type: buyer }),
    onSuccess: () => {
      notifications.show({ color: "green", message: "Pembelian langsung disimpan." });
      backToQueue();
    },
    onError: failed("Pembelian gagal"),
  });

  const merge = useMutation({
    mutationFn: async (ids: number[]) => (await api.post<TransactionDetail>("/transactions/merge/", { ids })).data,
    onSuccess: async (t) => {
      await refreshQueue();
      select(t);
    },
    onError: failed("Gagal menggabungkan"),
  });

  const show = useMutation({
    mutationFn: (id: number) => api.post(`/transactions/${id}/show/`),
    onSuccess: () => void refreshQueue(),
    onError: failed("Gagal menampilkan di tablet"),
  });

  const cancel = useMutation({
    mutationFn: (id: number) => api.post(`/transactions/${id}/cancel/`),
    onSuccess: (_, id) => {
      if (id === selectedId) backToQueue();
      setCancelling(null);
      void refreshQueue();
    },
    onError: (err) => {
      setCancelling(null);
      failed("Gagal membatalkan")(err);
    },
  });

  const items = menu.data ?? [];
  const total = items.reduce((sum, i) => sum + i.price * (quantities[i.id] ?? 0), 0);
  const allowance = selected?.allowance ?? 0;
  const calc = calculate(total, allowance);
  const busy = send.isPending || purchase.isPending || merge.isPending;
  const mergeable = selected?.participants.length === 1 ? drafts.filter((t) => t.id !== selected.id && t.participants.length === 1) : [];

  const renderOrder = (t: TransactionDetail) => (
    <Stack gap="md">
      <div>
        <Text fw={700} fz={26} lh={1.2}>
          {names(t)}
        </Text>
        <Text c="dimmed">
          NIP {t.participants.map((p) => p.nip).join(", ")} · Shift {t.shift_name}
        </Text>
      </div>
      <Divider />
      <Figure label="Total" value={rupiah(total)} />
      <Figure label="Kuota" value={rupiah(allowance)} />
      <Figure label="Bayar tunai" value={rupiah(calc.shortfall)} big />
      {calc.forfeited > 0 && total > 0 && (
        <Text size="sm" c="dimmed">
          Sisa kuota {rupiah(calc.forfeited)} hangus.
        </Text>
      )}
      <Divider />
      <Button size="lg" disabled={total === 0} loading={send.isPending} onClick={() => send.mutate(t.id)}>
        {needSign
          ? calc.shortfall > 0 ? "Uang diterima, lanjut TTD" : "Lanjut tanda tangan"
          : calc.shortfall > 0 ? "Uang diterima, simpan" : "Simpan"}
      </Button>
      {mergeable.length > 0 && (
        <Select
          placeholder="Gabung dengan karyawan lain"
          data={mergeable.map((m) => ({ value: String(m.id), label: names(m) }))}
          value={null}
          onChange={(v) => v && merge.mutate([t.id, Number(v)])}
          disabled={busy}
        />
      )}
      <Button variant="default" onClick={backToQueue} disabled={busy}>
        Kembali ke antrean
      </Button>
      <Button variant="subtle" color="red" onClick={() => setCancelling(t)} disabled={busy}>
        Batalkan antrean ini
      </Button>
    </Stack>
  );

  const renderPurchase = () => (
    <Stack gap="md">
      <Text fw={700} fz={26} lh={1.2}>
        Pembelian langsung
      </Text>
      <div>
        <Text fw={600} mb={4}>
          Pembeli
        </Text>
        <Group grow>
          {(["karyawan", "tamu"] as const).map((value) => (
            <Button key={value} size="lg" variant={buyer === value ? "filled" : "default"} aria-pressed={buyer === value} onClick={() => setBuyer(value)} disabled={busy}>
              {value === "karyawan" ? "Karyawan" : "Tamu"}
            </Button>
          ))}
        </Group>
      </div>
      <Divider />
      <Figure label="Total" value={rupiah(total)} />
      <Figure label="Bayar tunai" value={rupiah(total)} big />
      <Divider />
      <Button size="lg" disabled={total === 0 || buyer === null} loading={purchase.isPending} onClick={() => purchase.mutate()}>
        Uang diterima, simpan
      </Button>
      <Button variant="default" onClick={backToQueue} disabled={busy}>
        Kembali ke antrean
      </Button>
    </Stack>
  );

  const renderQueue = () => (
    <Stack gap="md">
      {scanning ? (
        <ScanBox title="Scan kartu karyawan" loading={scan.isPending} error={scanError} onScan={(code) => scan.mutate(code)} onCancel={() => setScanning(false)} />
      ) : (
        <Button size="lg" onClick={() => setScanning(true)}>
          Scan kartu
        </Button>
      )}
      <Button
        variant="default"
        size="lg"
        onClick={() => {
          backToQueue();
          setDirect(true);
        }}
      >
        Pembelian langsung
      </Button>
      <Divider />
      <Text fw={700}>Antrean ({drafts.length})</Text>
      {queue.isError && <Alert color="red">{errorMessage(queue.error)}</Alert>}
      {drafts.length === 0 && <Text c="dimmed">Belum ada karyawan dalam antrean.</Text>}
      {drafts.map((t) => (
        <Button key={t.id} variant="default" size="lg" justify="space-between" rightSection={<Text c="dimmed">{time(t.created_at)}</Text>} onClick={() => select(t)}>
          {names(t)}
        </Button>
      ))}
      {waiting.length > 0 && (
        <>
          <Divider />
          <Text fw={700}>Menunggu tanda tangan ({waiting.length})</Text>
          {waiting.map((t) => (
            <Paper key={t.id} withBorder p="sm">
              <Text fw={600}>{names(t)}</Text>
              <Text size="sm" c="dimmed">
                Total {rupiah(t.total)} · tunai {rupiah(t.kekurangan)}
              </Text>
              <Group gap="xs" mt="xs">
                {singleMode ? (
                  <Button size="sm" onClick={() => setSigningId(t.id)}>
                    Tanda tangan
                  </Button>
                ) : t.tablet_shown ? (
                  <Text size="sm" fw={600}>
                    Tampil di tablet
                  </Text>
                ) : (
                  <Button size="sm" disabled={shown !== null} loading={show.isPending && show.variables === t.id} onClick={() => show.mutate(t.id)}>
                    Tampilkan di tablet
                  </Button>
                )}
                <Button size="sm" variant="subtle" color="red" onClick={() => setCancelling(t)}>
                  Batalkan
                </Button>
              </Group>
            </Paper>
          ))}
        </>
      )}
    </Stack>
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "calc(100dvh - 56px - 2 * var(--mantine-spacing-lg))", minHeight: 480 }}>
      <Title order={3} mb="sm">
        Kasir
      </Title>
      {menu.isLoading || config.isLoading ? (
        <Center py="xl">
          <Loader />
        </Center>
      ) : menu.isError || (config.isError && !config.data) ? (
        <Alert color="red" title="Data kasir tidak dapat dimuat">
          <Stack gap="sm" align="flex-start">
            <Text>{errorMessage(menu.error ?? config.error)}</Text>
            <Button
              variant="default"
              onClick={() => {
                void menu.refetch();
                void config.refetch();
              }}
            >
              Coba lagi
            </Button>
          </Stack>
        </Alert>
      ) : (
        <div style={{ display: "flex", gap: 16, flex: 1, minHeight: 0 }}>
          {/* Menu aktif setelah petugas memilih karyawan atau pembelian langsung */}
          <MenuGrid items={items} quantities={quantities} onChange={(id, qty) => setQuantities((q) => ({ ...q, [id]: Math.max(0, qty) }))} disabled={(!selected && !direct) || busy} />
          <Paper withBorder p="lg" w={380} style={{ flexShrink: 0, overflowY: "auto" }}>
            {direct ? renderPurchase() : selected ? renderOrder(selected) : renderQueue()}
          </Paper>
        </div>
      )}
      {singleMode && signing.data && (
        <SigningDialog tx={signing.data} opened={signing.data.status === "menunggu_ttd"} onClose={() => setSigningId(null)} />
      )}
      <ConfirmDialog
        opened={cancelling !== null}
        title="Batalkan transaksi"
        message={`Batalkan transaksi ${cancelling ? names(cancelling) : ""}? Kuota makan hari ini kembali tersedia.`}
        confirmLabel="Batalkan transaksi"
        loading={cancel.isPending}
        onConfirm={() => cancelling && cancel.mutate(cancelling.id)}
        onCancel={() => setCancelling(null)}
      />
    </div>
  );
}