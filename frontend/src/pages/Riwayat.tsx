import "@mantine/dates/styles.css";
import "dayjs/locale/id";

import { Alert, Badge, Button, Center, Group, Loader, Modal, Pagination, Select, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { DatePickerInput, DatesProvider } from "@mantine/dates";
import { notifications } from "@mantine/notifications";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { api, errorMessage } from "../lib/api";
import { fieldErrors } from "../lib/apiHelpers";
import { useAuth } from "../lib/auth";
import type { Paginated } from "../lib/employeeTypes";
import { rupiah } from "../lib/format";
import type { TransactionDetail } from "../lib/kasirApi";

const PAGE_SIZE = 20;
const STATUS_LABEL: Record<string, string> = { menunggu_ttd: "Menunggu tanda tangan", selesai: "Selesai", batal: "Batal" };
const STATUS_COLOR: Record<string, string> = { menunggu_ttd: "yellow", selesai: "gray", batal: "red" };

type Row = TransactionDetail & { petugas_id: number };

function VoidModal({ tx, onClose }: { tx: Row | null; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setReason("");
    setError(null);
  }, [tx]);

  const run = useMutation({
    mutationFn: (id: number) => api.post(`/transactions/${id}/void/`, { reason: reason.trim() }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["history"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      notifications.show({ color: "green", message: "Transaksi di-void. Jatah karyawan tersedia kembali." });
      onClose();
    },
    onError: (err) => setError(fieldErrors(err).reason ?? errorMessage(err)),
  });

  return (
    <Modal opened={tx !== null} onClose={onClose} title="Void transaksi" centered>
      {tx && (
        <Stack gap="md">
          <Text>
            Void transaksi {tx.participants.map((p) => p.name).join(", ")} ({rupiah(tx.total)})? Jatah kembali tersedia dan transaksi tidak masuk laporan jatah. Tindakan ini dicatat di log aktivitas.
          </Text>
          <TextInput label="Alasan" placeholder="Contoh: salah memilih menu" value={reason} onChange={(e) => setReason(e.currentTarget.value)} error={error} data-autofocus />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Batal
            </Button>
            <Button
              color="red"
              loading={run.isPending}
              onClick={() => (reason.trim() ? run.mutate(tx.id) : setError("Alasan wajib diisi."))}
            >
              Void transaksi
            </Button>
          </Group>
        </Stack>
      )}
    </Modal>
  );
}

export function Riwayat() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const isAdmin = user?.role === "super_admin";
  const [date, setDate] = useState<Date>(new Date());
  const [status, setStatus] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [cancelTarget, setCancelTarget] = useState<Row | null>(null);
  const [voidTarget, setVoidTarget] = useState<Row | null>(null);

  const day = dayjs(date).format("YYYY-MM-DD");
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["history", { day, status, page, isAdmin }],
    queryFn: async () =>
      (
        await api.get<Paginated<Row>>("/transactions/history/", {
          params: { date: isAdmin ? day : undefined, status: status || undefined, page, page_size: PAGE_SIZE },
        })
      ).data,
    placeholderData: keepPreviousData,
    refetchInterval: 15_000,
  });

  useEffect(() => {
    if (isError && page > 1) setPage(1);
  }, [isError, page]);

  const cancel = useMutation({
    mutationFn: (id: number) => api.post(`/transactions/${id}/cancel/`),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["history"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      notifications.show({ color: "green", message: "Transaksi dibatalkan. Jatah karyawan tersedia kembali." });
      setCancelTarget(null);
    },
    onError: (err) => {
      setCancelTarget(null);
      notifications.show({ color: "red", title: "Gagal membatalkan", message: errorMessage(err) });
      queryClient.invalidateQueries({ queryKey: ["history"] });
    },
  });

  const count = data?.count ?? 0;
  const pages = Math.max(1, Math.ceil(count / PAGE_SIZE));

  return (
    <DatesProvider settings={{ locale: "id", firstDayOfWeek: 1 }}>
      <Stack gap="lg">
        <Title order={2}>Riwayat transaksi</Title>
        <Group align="flex-end">
          {isAdmin ? (
            <DatePickerInput
              size="md"
              w={220}
              label="Tanggal"
              valueFormat="DD MMMM YYYY"
              value={date}
              onChange={(v) => {
                if (v) {
                  setDate(v);
                  setPage(1);
                }
              }}
              maxDate={new Date()}
            />
          ) : (
            <Text c="dimmed">Transaksi hari ini</Text>
          )}
          <Select
            size="md"
            w={220}
            placeholder="Semua status"
            data={Object.entries(STATUS_LABEL).map(([value, label]) => ({ value, label }))}
            value={status}
            onChange={(v) => {
              setStatus(v);
              setPage(1);
            }}
            clearable
          />
        </Group>

        {isLoading ? (
          <Center py="xl">
            <Loader />
          </Center>
        ) : isError && !data ? (
          <Alert color="red" title="Riwayat tidak dapat dimuat">
            <Stack gap="sm" align="flex-start">
              <Text>{errorMessage(error)}</Text>
              <Button variant="default" onClick={() => refetch()}>
                Coba lagi
              </Button>
            </Stack>
          </Alert>
        ) : count === 0 ? (
          <Text c="dimmed" py="xl" ta="center">
            {status ? "Tidak ada transaksi dengan status ini." : isAdmin ? "Tidak ada transaksi pada tanggal ini." : "Belum ada transaksi hari ini."}
          </Text>
        ) : (
          <>
            <Table.ScrollContainer minWidth={820}>
              <Table verticalSpacing="sm" highlightOnHover>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>Jam</Table.Th>
                    <Table.Th>Karyawan</Table.Th>
                    <Table.Th>Menu</Table.Th>
                    <Table.Th ta="right">Total</Table.Th>
                    <Table.Th ta="right">Kekurangan</Table.Th>
                    <Table.Th>Status</Table.Th>
                    <Table.Th />
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {data?.results.map((t) => {
                    const mine = t.petugas_id === user?.id;
                    return (
                      <Table.Tr key={t.id} c={t.status === "batal" ? "dimmed" : undefined}>
                        <Table.Td>{new Date(t.created_at).toLocaleTimeString("id-ID", { hour: "2-digit", minute: "2-digit" })}</Table.Td>
                        <Table.Td fw={500}>{t.participants.map((p) => p.name).join(", ")}</Table.Td>
                        <Table.Td>{t.items.length ? t.items.map((i) => `${i.name} ×${i.qty}`).join(", ") : "Hanya nasi dan sayur"}</Table.Td>
                        <Table.Td ta="right">{rupiah(t.total)}</Table.Td>
                        <Table.Td ta="right">{rupiah(t.kekurangan)}</Table.Td>
                        <Table.Td>
                          <Badge variant="light" color={STATUS_COLOR[t.status] ?? "gray"}>
                            {STATUS_LABEL[t.status] ?? t.status}
                          </Badge>
                          {t.status === "batal" && t.void_reason && (
                            <Text size="xs" c="dimmed">
                              {t.void_reason}
                            </Text>
                          )}
                        </Table.Td>
                        <Table.Td>
                          <Group gap="xs" justify="flex-end" wrap="nowrap">
                            {t.status === "menunggu_ttd" && (isAdmin || mine) && (
                              <Button size="sm" variant="subtle" color="red" onClick={() => setCancelTarget(t)}>
                                Batalkan
                              </Button>
                            )}
                            {isAdmin && t.status !== "batal" && (
                              <Button size="sm" variant="subtle" color="red" onClick={() => setVoidTarget(t)}>
                                Void
                              </Button>
                            )}
                          </Group>
                        </Table.Td>
                      </Table.Tr>
                    );
                  })}
                </Table.Tbody>
              </Table>
            </Table.ScrollContainer>
            <Group justify="space-between">
              <Text c="dimmed" size="sm">
                {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, count)} dari {count} transaksi
              </Text>
              {pages > 1 && <Pagination total={pages} value={page} onChange={setPage} />}
            </Group>
          </>
        )}

        <ConfirmDialog
          opened={cancelTarget !== null}
          title="Batalkan transaksi"
          message="Batalkan transaksi ini? Jatah karyawan kembali tersedia dan transaksi tidak masuk laporan."
          confirmLabel="Batalkan transaksi"
          loading={cancel.isPending}
          onConfirm={() => cancelTarget && cancel.mutate(cancelTarget.id)}
          onCancel={() => setCancelTarget(null)}
        />
        <VoidModal tx={voidTarget} onClose={() => setVoidTarget(null)} />
      </Stack>
    </DatesProvider>
  );
}
