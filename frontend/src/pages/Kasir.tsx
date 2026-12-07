import { Alert, Button, Center, Divider, Group, Loader, Modal, Paper, Stack, Text, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { MenuGrid } from "../components/kasir/MenuGrid";
import { SigningDialog } from "../components/kasir/SigningDialog";
import { ScanBox } from "../components/kasir/ScanBox";
import { api, errorMessage } from "../lib/api";
import { rupiah } from "../lib/format";
import { calculate, type ScannedPerson, type ScanResult, type TransactionDetail } from "../lib/kasirApi";
import type { MenuItem } from "../lib/menuApi";
import { useKeepAwake } from "../lib/useKeepAwake";

type Scanning = null | "first" | "second";

function Figure({ label, value, big }: { label: string; value: string; big?: boolean }) {
  return (
    <Group justify="space-between" align="baseline" wrap="nowrap">
      <Text size={big ? "lg" : "md"} fw={big ? 600 : 400} c={big ? undefined : "dimmed"}>
        {label}
      </Text>
      <Text fw={700} fz={big ? 34 : 22}>
        {value}
      </Text>
    </Group>
  );
}

function PersonLine({ name, nik, shift, extra }: { name: string; nik: string; shift?: string; extra?: ReactNode }) {
  return (
    <div>
      <Text fw={700} fz={26} lh={1.2}>
        {name}
      </Text>
      <Text c="dimmed">
        NIK {nik}
        {shift ? ` · Shift ${shift}` : ""}
      </Text>
      {extra}
    </div>
  );
}

export function Kasir() {
  useKeepAwake();
  const queryClient = useQueryClient();
  const [quantities, setQuantities] = useState<Record<number, number>>({});
  const [people, setPeople] = useState<ScannedPerson[]>([]);
  const [scanning, setScanning] = useState<Scanning>(null);
  const [scanError, setScanError] = useState<string | null>(null);
  const [txId, setTxId] = useState<number | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [confirmStaple, setConfirmStaple] = useState(false);
  const [signingOpen, setSigningOpen] = useState(false);

  const menu = useQuery({
    queryKey: ["menu", "active"],
    queryFn: async () => (await api.get<MenuItem[]>("/menu/", { params: { is_active: true } })).data,
    refetchOnMount: "always",
  });

  // Mode satu tablet: tanda tangan di tablet kasir ini (diatur super_admin di Pengaturan)
  const config = useQuery({
    queryKey: ["kasir", "config"],
    queryFn: async () => (await api.get<{ single_tablet_mode: boolean }>("/transactions/config/")).data,
    refetchOnMount: "always",
  });
  const singleMode = config.data?.single_tablet_mode ?? false;

  // Setelah transaksi dikirim, cek status tiap 2 detik sampai selesai atau batal
  const tx = useQuery({
    queryKey: ["transaction", txId],
    queryFn: async () => (await api.get<TransactionDetail>(`/transactions/${txId}/`)).data,
    enabled: txId !== null,
    refetchInterval: (q) => (q.state.data?.status === "menunggu_ttd" ? 2000 : false),
  });

  const reset = () => {
    setQuantities({});
    setPeople([]);
    setScanning(null);
    setScanError(null);
    setTxId(null);
    setConfirmCancel(false);
    setConfirmStaple(false);
    setSigningOpen(false);
  };

  const scan = useMutation({
    mutationFn: async (code: string) => ({ code, ...(await api.post<ScanResult>("/transactions/scan/", { code })).data }),
    onSuccess: (person) => {
      if (people.some((p) => p.employee.id === person.employee.id)) {
        setScanError("Kartu ini sudah dipindai.");
        return;
      }
      setPeople((prev) => [...prev, person]);
      setScanning(null);
      setScanError(null);
    },
    onError: (err) => setScanError(errorMessage(err)),
  });

  const submit = useMutation({
    mutationFn: async () =>
      (
        await api.post<TransactionDetail>("/transactions/", {
          items: Object.entries(quantities)
            .filter(([, qty]) => qty > 0)
            .map(([id, qty]) => ({ menu: Number(id), qty })),
          codes: people.map((p) => p.code),
          // Tanpa menu = hanya nasi dan sayur; server mewajibkan konfirmasi eksplisit ini
          staple_only: !Object.values(quantities).some((qty) => qty > 0),
        })
      ).data,
    onSuccess: (data) => {
      queryClient.setQueryData(["transaction", data.id], data);
      setTxId(data.id);
      setConfirmStaple(false);
      if (singleMode) setSigningOpen(true);
    },
    // Data kasir tetap ada agar petugas bisa memperbaiki (mis. Ganti karyawan) tanpa mengulang dari awal
    onError: (err) => {
      setConfirmStaple(false);
      notifications.show({ color: "red", title: "Transaksi gagal", message: errorMessage(err) });
    },
  });

  const cancel = useMutation({
    mutationFn: async () => (await api.post(`/transactions/${txId}/cancel/`)).data,
    onSuccess: () => {
      notifications.show({ color: "green", message: "Transaksi dibatalkan. Jatah karyawan tersedia kembali." });
      reset();
    },
    onError: (err) => {
      setConfirmCancel(false);
      notifications.show({ color: "red", title: "Gagal membatalkan", message: errorMessage(err) });
      queryClient.invalidateQueries({ queryKey: ["transaction", txId] });
    },
  });

  const items = menu.data ?? [];
  const lines = items.filter((i) => (quantities[i.id] ?? 0) > 0);
  const total = lines.reduce((sum, i) => sum + i.price * quantities[i.id], 0);
  const allowance = people.reduce((sum, p) => sum + p.allowance, 0);
  const calc = calculate(total, allowance);
  const locked = txId !== null || submit.isPending;

  const setQty = (id: number, qty: number) => setQuantities((prev) => ({ ...prev, [id]: Math.max(0, qty) }));
  const startScan = (which: Exclude<Scanning, null>) => {
    setScanError(null);
    setScanning(which);
  };

  const renderPanel = () => {
    // 5. Transaksi sudah dikirim: menunggu tanda tangan
    if (txId !== null) {
      const t = tx.data;
      if (!t) {
        return tx.isError ? (
          <Alert color="red" title="Status transaksi tidak dapat dimuat">
            <Text>{errorMessage(tx.error)}</Text>
          </Alert>
        ) : (
          <Center py="xl">
            <Loader />
          </Center>
        );
      }
      return (
        <Stack gap="md">
          <Stack gap="sm">
            {t.participants.map((p) => (
              <PersonLine
                key={p.id}
                name={p.name}
                nik={p.nik}
                extra={t.participants.length > 1 || p.signed ? <Text size="sm">{p.signed ? "Sudah tanda tangan" : "Belum tanda tangan"}</Text> : undefined}
              />
            ))}
          </Stack>
          <Divider />
          <Figure label="Total" value={rupiah(t.total)} />
          <Figure label="Jatah dipakai" value={rupiah(t.jatah_dipakai)} />
          <Figure label="Kekurangan (bayar tunai)" value={rupiah(t.kekurangan)} big />
          <Divider />
          {t.status === "menunggu_ttd" && (
            <>
              {singleMode ? (
                <>
                  <Text fw={600}>Serahkan tablet ke karyawan untuk tanda tangan.</Text>
                  <Button onClick={() => setSigningOpen(true)}>Buka layar tanda tangan</Button>
                </>
              ) : (
                <Group gap="sm" wrap="nowrap">
                  <Loader size="sm" />
                  <Text fw={600}>Menunggu tanda tangan di tablet</Text>
                </Group>
              )}
              <Button variant="default" color="red" onClick={() => setConfirmCancel(true)}>
                Batalkan transaksi
              </Button>
            </>
          )}
          {t.status === "selesai" && (
            <>
              <Text fw={600} c="green.8">
                Transaksi selesai.
              </Text>
              <Button onClick={reset}>Transaksi baru</Button>
            </>
          )}
          {t.status === "batal" && (
            <>
              <div>
                <Text fw={600} c="red.7">
                  Transaksi dibatalkan.
                </Text>
                {t.void_reason && <Text size="sm" c="dimmed">{t.void_reason}</Text>}
              </div>
              <Button onClick={reset}>Transaksi baru</Button>
            </>
          )}
        </Stack>
      );
    }

    // 2. Menunggu scan
    if (scanning) {
      return (
        <ScanBox
          title={scanning === "first" ? "Scan kartu karyawan" : "Scan kartu karyawan kedua"}
          loading={scan.isPending}
          error={scanError}
          onScan={(code) => scan.mutate(code)}
          onCancel={() => setScanning(null)}
        />
      );
    }

    // 1. Belum ada karyawan
    if (people.length === 0) {
      return (
        <Stack gap="md">
          <Figure label="Total" value={rupiah(total)} big />
          {total === 0 && <Text c="dimmed">Pilih menu, lalu scan kartu. Tanpa menu berarti hanya nasi dan sayur.</Text>}
          <Button onClick={() => startScan("first")}>Scan kartu</Button>
          {lines.length > 0 && (
            <Button variant="default" onClick={() => setQuantities({})}>
              Kosongkan menu
            </Button>
          )}
        </Stack>
      );
    }

    // 3. Karyawan sudah dipindai, siap dikirim
    return (
      <Stack gap="md">
        <Stack gap="sm">
          {people.map((p) => (
            <PersonLine
              key={p.employee.id}
              name={p.employee.name}
              nik={p.employee.nik}
              shift={p.employee.shift_name}
              extra={people.length > 1 ? <Text size="sm">Jatah {rupiah(p.allowance)}</Text> : undefined}
            />
          ))}
        </Stack>
        <Divider />
        <Figure label="Total" value={rupiah(total)} />
        <Figure label={people.length > 1 ? "Jatah gabungan" : "Jatah"} value={rupiah(allowance)} />
        <Figure label="Kekurangan (bayar tunai)" value={rupiah(calc.shortfall)} big />
        {calc.forfeited > 0 && total > 0 && <Text size="sm" c="dimmed">Sisa jatah {rupiah(calc.forfeited)} hangus.</Text>}
        <Divider />
        <Button loading={submit.isPending} onClick={() => (lines.length === 0 ? setConfirmStaple(true) : submit.mutate())}>
          Kirim ke tanda tangan
        </Button>
        <Group grow>
          {people.length < 2 && (
            <Button variant="default" onClick={() => startScan("second")}>
              Tambah barcode kedua
            </Button>
          )}
          <Button variant="default" onClick={() => setPeople([])}>
            Ganti karyawan
          </Button>
        </Group>
      </Stack>
    );
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "calc(100dvh - 56px - 2 * var(--mantine-spacing-lg))", minHeight: 480 }}>
      <Title order={3} mb="sm">
        Kasir
      </Title>
      {menu.isLoading ? (
        <Center py="xl">
          <Loader />
        </Center>
      ) : menu.isError ? (
        <Alert color="red" title="Menu tidak dapat dimuat">
          <Stack gap="sm" align="flex-start">
            <Text>{errorMessage(menu.error)}</Text>
            <Button variant="default" onClick={() => menu.refetch()}>
              Coba lagi
            </Button>
          </Stack>
        </Alert>
      ) : items.length === 0 && txId === null ? (
        <Text c="dimmed" py="xl" ta="center">
          Belum ada menu aktif. Aktifkan menu di halaman Menu.
        </Text>
      ) : (
        <div style={{ display: "flex", gap: 16, flex: 1, minHeight: 0 }}>
          <MenuGrid items={items} quantities={quantities} onChange={setQty} disabled={locked} />
          <Paper withBorder p="lg" w={380} style={{ flexShrink: 0, overflowY: "auto" }}>
            {renderPanel()}
          </Paper>
        </div>
      )}
      {singleMode && tx.data && (
        <SigningDialog tx={tx.data} opened={signingOpen && tx.data.status === "menunggu_ttd"} onClose={() => setSigningOpen(false)} />
      )}
      <Modal opened={confirmStaple} onClose={() => setConfirmStaple(false)} title="Tanpa menu tambahan" centered>
        <Text mb="lg">Belum ada menu dipilih. Karyawan hanya mengambil nasi dan sayur? Jatah hari ini tetap terpakai.</Text>
        <Group justify="flex-end">
          <Button variant="default" onClick={() => setConfirmStaple(false)}>
            Kembali pilih menu
          </Button>
          <Button loading={submit.isPending} onClick={() => submit.mutate()}>
            Ya, hanya nasi dan sayur
          </Button>
        </Group>
      </Modal>
      <ConfirmDialog
        opened={confirmCancel}
        title="Batalkan transaksi"
        message="Batalkan transaksi ini? Jatah karyawan kembali tersedia dan transaksi tidak masuk laporan."
        confirmLabel="Batalkan transaksi"
        loading={cancel.isPending}
        onConfirm={() => cancel.mutate()}
        onCancel={() => setConfirmCancel(false)}
      />
    </div>
  );
}
