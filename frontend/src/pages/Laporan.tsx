import "@mantine/dates/styles.css";
import "dayjs/locale/id";

import { Alert, Badge, Button, Center, Group, Loader, Paper, Select, SegmentedControl, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { DatePickerInput, DatesProvider, MonthPickerInput } from "@mantine/dates";
import { useDebouncedValue } from "@mantine/hooks";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery } from "@tanstack/react-query";
import dayjs from "dayjs";
import { useState } from "react";
import { api, errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Employee, Paginated, Position, Shift } from "../lib/employeeTypes";
import { rupiah } from "../lib/format";
import {
  downloadReport,
  PREVIEW_ROWS,
  shortDate,
  toParams,
  type DetailPreview,
  type JatahPreview,
  type Output,
  type PeriodKind,
  type ReportFilters,
  type ReportKind,
  type SummaryPreview,
} from "../lib/reportApi";

const STATUS_COLOR: Record<string, string> = { selesai: "gray", menunggu_ttd: "yellow", batal: "red" };

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <Paper withBorder p="md">
      <Text size="sm" c="dimmed">
        {label}
      </Text>
      <Text fz={26} fw={700}>
        {value}
      </Text>
    </Paper>
  );
}

function JatahTable({ data }: { data: JatahPreview }) {
  return (
    <Stack gap="sm">
      <Table.ScrollContainer minWidth={560}>
        <Table verticalSpacing="xs">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>No</Table.Th>
              <Table.Th>Tanggal</Table.Th>
              <Table.Th>NIK</Table.Th>
              <Table.Th>Nama</Table.Th>
              <Table.Th>Shift</Table.Th>
              <Table.Th ta="right">Jatah terpakai</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.rows.map((r) => (
              <Table.Tr key={r.no}>
                <Table.Td>{r.no}</Table.Td>
                <Table.Td>{shortDate(r.date)}</Table.Td>
                <Table.Td>{r.nik}</Table.Td>
                <Table.Td fw={500}>{r.name}</Table.Td>
                <Table.Td>{r.shift}</Table.Td>
                <Table.Td ta="right">{rupiah(r.jatah)}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      <Text size="sm" c="dimmed">
        Menampilkan {data.rows.length} dari {data.total_rows} baris. Total jatah terpakai {rupiah(data.total_jatah)}.
        {data.total_rows > PREVIEW_ROWS && " Unduh PDF atau Excel untuk laporan lengkap dengan tanda tangan."}
      </Text>
    </Stack>
  );
}

function DetailTable({ data }: { data: DetailPreview }) {
  return (
    <Stack gap="sm">
      <Table.ScrollContainer minWidth={720}>
        <Table verticalSpacing="xs">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Waktu</Table.Th>
              <Table.Th>Karyawan</Table.Th>
              <Table.Th>Menu</Table.Th>
              <Table.Th ta="right">Total</Table.Th>
              <Table.Th ta="right">Jatah</Table.Th>
              <Table.Th ta="right">Kekurangan</Table.Th>
              <Table.Th>Status</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.rows.map((r, i) => (
              <Table.Tr key={i} c={r.status === "batal" ? "dimmed" : undefined}>
                <Table.Td>
                  {shortDate(r.date)} {r.time}
                </Table.Td>
                <Table.Td fw={500}>{r.participants.map((p) => p.name).join(", ")}</Table.Td>
                <Table.Td>{r.items.length ? r.items.map((it) => `${it.name} ×${it.qty}`).join(", ") : "Hanya nasi dan sayur"}</Table.Td>
                <Table.Td ta="right">{rupiah(r.total)}</Table.Td>
                <Table.Td ta="right">{rupiah(r.jatah)}</Table.Td>
                <Table.Td ta="right">{rupiah(r.kekurangan)}</Table.Td>
                <Table.Td>
                  <Badge variant="light" color={STATUS_COLOR[r.status] ?? "gray"}>
                    {r.status_label}
                  </Badge>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      <Text size="sm" c="dimmed">
        Menampilkan {data.rows.length} dari {data.total_rows} transaksi. Total transaksi selesai: {rupiah(data.totals.total)}, jatah {rupiah(data.totals.jatah)}, kekurangan {rupiah(data.totals.kekurangan)}. Transaksi batal tidak dihitung.
      </Text>
    </Stack>
  );
}

function SummaryView({ data }: { data: SummaryPreview }) {
  const unit = data.days > 1 ? "karyawan-hari" : "karyawan";
  return (
    <Stack gap="lg">
      {data.days === 0 && <Text c="dimmed">Belum ada transaksi selesai pada periode ini.</Text>}
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
        <Stat label={`Mengambil jatah (${unit})`} value={String(data.took)} />
        <Stat label={`Tidak mengambil, jatah hangus (${unit})`} value={String(data.not_took)} />
        <Stat label="Hari operasional" value={String(data.days)} />
        <Stat label="Total jatah terpakai" value={rupiah(data.total_jatah)} />
        <Stat label="Total kekurangan tunai" value={rupiah(data.total_kekurangan)} />
        <Stat label="Transaksi selesai" value={String(data.transactions)} />
      </SimpleGrid>
      <div>
        <Text fw={600} mb="xs">
          Menu terlaris
        </Text>
        {data.top_menu.length === 0 ? (
          <Text c="dimmed">Belum ada penjualan menu.</Text>
        ) : (
          <Table verticalSpacing="xs" maw={560}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>No</Table.Th>
                <Table.Th>Menu</Table.Th>
                <Table.Th ta="right">Terjual</Table.Th>
                <Table.Th ta="right">Nilai</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.top_menu.map((m, i) => (
                <Table.Tr key={m.name}>
                  <Table.Td>{i + 1}</Table.Td>
                  <Table.Td fw={500}>{m.name}</Table.Td>
                  <Table.Td ta="right">{m.qty}</Table.Td>
                  <Table.Td ta="right">{rupiah(m.value)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </div>
    </Stack>
  );
}

export function Laporan() {
  const { user } = useAuth();
  const isAdmin = user?.role === "super_admin";
  const [kind, setKind] = useState<ReportKind>("jatah");
  const [period, setPeriod] = useState<PeriodKind>("daily");
  const [date, setDate] = useState<string>(dayjs().format("YYYY-MM-DD"));
  const [shift, setShift] = useState<string | null>(null);
  const [position, setPosition] = useState<string | null>(null);
  const [employee, setEmployee] = useState<{ value: string; label: string } | null>(null);
  const [empSearch, setEmpSearch] = useState("");
  const [debouncedSearch] = useDebouncedValue(empSearch, 300);

  const filters: ReportFilters = {
    period,
    date,
    shift,
    employee: employee?.value ?? null,
    position,
  };

  const shifts = useQuery({ queryKey: ["shifts"], queryFn: async () => (await api.get<Shift[]>("/shifts/")).data });
  const positions = useQuery({ queryKey: ["positions", "list", "all"], queryFn: async () => (await api.get<Position[]>("/positions/")).data, enabled: isAdmin && kind === "detail" });
  const employees = useQuery({
    queryKey: ["employees", "picker", debouncedSearch],
    queryFn: async () => (await api.get<Paginated<Employee>>("/employees/", { params: { search: debouncedSearch || undefined, page_size: 20 } })).data.results,
    enabled: isAdmin && kind === "detail",
  });

  const preview = useQuery({
    queryKey: ["report", kind, filters],
    queryFn: async () => (await api.get(`/reports/${kind}/`, { params: toParams(kind, filters) })).data as JatahPreview | DetailPreview | SummaryPreview,
  });

  const download = useMutation({
    mutationFn: (output: Output) => downloadReport(kind, filters, output),
    onError: (err: Error) => notifications.show({ color: "red", title: "Gagal mengunduh laporan", message: err.message }),
  });

  const employeeOptions = (employees.data ?? []).map((e) => ({ value: String(e.id), label: `${e.nik} - ${e.name}` }));
  if (employee && !employeeOptions.some((o) => o.value === employee.value)) employeeOptions.unshift(employee);

  const kinds = [
    { value: "jatah", label: "Jatah makan" },
    { value: "ringkasan", label: "Ringkasan" },
    ...(isAdmin ? [{ value: "detail", label: "Detail karyawan" }] : []),
  ];

  return (
    <DatesProvider settings={{ locale: "id", firstDayOfWeek: 1 }}>
      <Stack gap="lg">
        <Group justify="space-between">
          <Title order={2}>Laporan</Title>
          <Group>
            <Button variant="default" loading={download.isPending && download.variables === "xlsx"} onClick={() => download.mutate("xlsx")}>
              Unduh Excel
            </Button>
            <Button loading={download.isPending && download.variables === "pdf"} onClick={() => download.mutate("pdf")}>
              Unduh PDF
            </Button>
          </Group>
        </Group>

        <Paper withBorder p="md">
          <Stack gap="md">
            <SegmentedControl size="md" data={kinds} value={kind} onChange={(v) => setKind(v as ReportKind)} />
            <Group align="flex-end">
              <SegmentedControl
                size="md"
                data={[
                  { value: "daily", label: "Harian" },
                  { value: "weekly", label: "Mingguan" },
                  { value: "monthly", label: "Bulanan" },
                ]}
                value={period}
                onChange={(v) => setPeriod(v as PeriodKind)}
              />
              {period === "monthly" ? (
                <MonthPickerInput
                  size="md"
                  w={200}
                  label="Bulan"
                  valueFormat="MMMM YYYY"
                  value={date}
                  onChange={(v) => v && setDate(v)}
                />
              ) : (
                <DatePickerInput
                  size="md"
                  w={220}
                  label={period === "weekly" ? "Tanggal dalam minggu" : "Tanggal"}
                  valueFormat="DD MMMM YYYY"
                  value={date}
                  onChange={(v) => v && setDate(v)}
                />
              )}
              <Select
                size="md"
                w={170}
                label="Shift"
                placeholder="Semua shift"
                data={(shifts.data ?? []).map((s) => ({ value: String(s.id), label: s.name }))}
                value={shift}
                onChange={setShift}
                clearable
              />
              {isAdmin && kind === "detail" && (
                <>
                  <Select
                    size="md"
                    w={260}
                    label="Karyawan"
                    placeholder="Semua karyawan"
                    searchable
                    clearable
                    data={employeeOptions}
                    value={employee?.value ?? null}
                    onChange={(v) => setEmployee(employeeOptions.find((o) => o.value === v) ?? null)}
                    onSearchChange={setEmpSearch}
                    filter={({ options }) => options}
                    nothingFoundMessage="Karyawan tidak ditemukan"
                  />
                  <Select
                    size="md"
                    w={200}
                    label="Jabatan"
                    placeholder="Semua jabatan"
                    data={(positions.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
                    value={position}
                    onChange={setPosition}
                    clearable
                  />
                </>
              )}
            </Group>
          </Stack>
        </Paper>

        <Paper withBorder p="md">
          {preview.isLoading ? (
            <Center py="xl">
              <Loader />
            </Center>
          ) : preview.isError ? (
            <Alert color="red" title="Laporan tidak dapat dimuat">
              <Stack gap="sm" align="flex-start">
                <Text>{errorMessage(preview.error)}</Text>
                <Button variant="default" onClick={() => preview.refetch()}>
                  Coba lagi
                </Button>
              </Stack>
            </Alert>
          ) : preview.data ? (
            <Stack gap="md">
              <div>
                <Text fw={600}>{preview.data.period.label}</Text>
                <Text size="sm" c="dimmed">
                  {preview.data.shift ? `Shift ${preview.data.shift}` : "Semua shift"}
                </Text>
              </div>
              {kind === "ringkasan" ? (
                <SummaryView data={preview.data as SummaryPreview} />
              ) : (preview.data as JatahPreview | DetailPreview).total_rows === 0 ? (
                <Text c="dimmed" py="lg" ta="center">
                  Tidak ada data pada periode ini.
                </Text>
              ) : kind === "jatah" ? (
                <JatahTable data={preview.data as JatahPreview} />
              ) : (
                <DetailTable data={preview.data as DetailPreview} />
              )}
            </Stack>
          ) : null}
        </Paper>
      </Stack>
    </DatesProvider>
  );
}
