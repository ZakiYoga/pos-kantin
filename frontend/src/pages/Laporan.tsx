import { Alert, Badge, Button, Center, Group, Loader, Paper, Select, SegmentedControl, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { DatePickerInput, MonthPickerInput } from "@mantine/dates";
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
  type AllowancePreview,
  type Output,
  type PeriodKind,
  type ReportFilters,
  type ReportKind,
  type SummaryPreview,
} from "../lib/reportApi";
import { EmptyTable } from "../components/EmptyTable";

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

function AllowanceTable({ data }: { data: AllowancePreview }) {
  return (
    <Stack gap="sm">
      <Table.ScrollContainer minWidth={560}>
        <Table verticalSpacing="xs">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>No</Table.Th>
              <Table.Th>Tanggal</Table.Th>
              <Table.Th>NIP</Table.Th>
              <Table.Th>Nama</Table.Th>
              <Table.Th>Shift</Table.Th>
              <Table.Th ta="right">Kuota terpakai</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.rows.map((r) => (
              <Table.Tr key={r.no}>
                <Table.Td>{r.no}</Table.Td>
                <Table.Td>{shortDate(r.date)}</Table.Td>
                <Table.Td>{r.nip}</Table.Td>
                <Table.Td fw={500}>{r.name}</Table.Td>
                <Table.Td>{r.shift}</Table.Td>
                <Table.Td ta="right">{rupiah(r.allowance_used)}</Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
      <Text size="sm" c="dimmed">
        Menampilkan {data.rows.length} dari {data.total_rows} baris. Total kuota terpakai {rupiah(data.total_allowance_used)}.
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
              <Table.Th>Karyawan / pembeli</Table.Th>
              <Table.Th>Menu</Table.Th>
              <Table.Th ta="right">Total</Table.Th>
              <Table.Th ta="right">Kuota</Table.Th>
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
                <Table.Td fw={500}>{r.participants.length ? r.participants.map((p) => p.name).join(", ") : r.kind_label}</Table.Td>
                <Table.Td>{r.items.length ? r.items.map((it) => `${it.name} ×${it.qty}`).join(", ") : "Hanya nasi dan sayur"}</Table.Td>
                <Table.Td ta="right">{rupiah(r.total)}</Table.Td>
                <Table.Td ta="right">{rupiah(r.allowance_used)}</Table.Td>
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
        Menampilkan {data.rows.length} dari {data.total_rows} transaksi. Total transaksi selesai: {rupiah(data.totals.total)}, kuota {rupiah(data.totals.allowance_used)}, kekurangan {rupiah(data.totals.kekurangan)}. Transaksi batal tidak dihitung.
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
        <Stat label={`Mengklaim kuota (${unit})`} value={String(data.took)} />
        <Stat label={`Tidak mengklaim, kuota hangus (${unit})`} value={String(data.not_took)} />
        <Stat label="Hari operasional" value={String(data.days)} />
        <Stat label="Total kuota terpakai" value={rupiah(data.total_allowance_used)} />
        <Stat label="Total kekurangan tunai" value={rupiah(data.total_kekurangan)} />
        <Stat label="Transaksi selesai" value={String(data.transactions)} />
        <Stat label="Pembelian karyawan" value={rupiah(data.total_beli_karyawan)} />
        <Stat label="Pembelian tamu" value={rupiah(data.total_beli_tamu)} />
        <Stat label="Total tunai disetor" value={rupiah(data.total_setoran)} />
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
  const [kind, setKind] = useState<ReportKind>("allowance");
  const [period, setPeriod] = useState<PeriodKind>("daily");
  const [date, setDate] = useState<string>(dayjs().format("YYYY-MM-DD"));
  const [shift, setShift] = useState<string | null>(null);
  const [position, setPosition] = useState<string | null>(null);
  const [employee, setEmployee] = useState<{ value: string; label: string } | null>(null);
  const [empSearch, setEmpSearch] = useState("");
  const [debouncedSearch] = useDebouncedValue(empSearch, 300);
  const [source, setSource] = useState<string | null>(null);

  const filters: ReportFilters = {
    period,
    date,
    shift,
    employee: employee?.value ?? null,
    position,
    source,
  };

  const isPurchase = kind === "detail" && (source === "karyawan" || source === "tamu");

  const shifts = useQuery({ queryKey: ["shifts"], queryFn: async () => (await api.get<Shift[]>("/shifts/")).data });
  const positions = useQuery({ queryKey: ["positions", "list", "all"], queryFn: async () => (await api.get<Position[]>("/positions/")).data, enabled: isAdmin && kind === "detail" });
  const employees = useQuery({
    queryKey: ["employees", "picker", debouncedSearch],
    queryFn: async () => (await api.get<Paginated<Employee>>("/employees/", { params: { search: debouncedSearch || undefined, page_size: 20 } })).data.results,
    enabled: isAdmin && kind === "detail",
  });

  const preview = useQuery({
    queryKey: ["report", kind, filters],
    queryFn: async () => (await api.get(`/reports/${kind}/`, { params: toParams(kind, filters) })).data as AllowancePreview | DetailPreview | SummaryPreview,
  });

  const download = useMutation({
    mutationFn: (output: Output) => downloadReport(kind, filters, output),
    onError: (err: Error) => notifications.show({ color: "red", title: "Gagal mengunduh laporan", message: err.message }),
  });

  const employeeOptions = (employees.data ?? []).map((e) => ({ value: String(e.id), label: `${e.nip} - ${e.name}` }));
  if (employee && !employeeOptions.some((o) => o.value === employee.value)) employeeOptions.unshift(employee);

  const kinds = [
    { value: "allowance", label: "Kuota makan" },
    { value: "ringkasan", label: "Ringkasan" },
    ...(isAdmin ? [{ value: "detail", label: "Detail karyawan" }] : []),
  ];

  const EMPTY_HEADERS = {
    allowance: ["No", "Tanggal", "NIP", "Nama", "Shift", "Kuota terpakai"],
    detail: ["Waktu", "Karyawan / Pembeli", "Menu", "Total", "Kuota", "Kekurangan", "Status"],
  };

  return (
    <>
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
            <Group align="flex-end" justify="space-between">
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
              <Group align="flex-end">
                {period === "monthly" ? (
                  <MonthPickerInput size="md" w={200} label="Bulan" valueFormat="MMMM YYYY" value={date} onChange={(v) => v && setDate(v)} />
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
                  disabled={isPurchase}
                />
                {isAdmin && kind === "detail" && (
                  <>
                    <Select
                      size="md"
                      w={220}
                      label="Jenis"
                      placeholder="Semua jenis"
                      data={[
                        { value: "allowance", label: "Klaim kuota" },
                        { value: "karyawan", label: "Pembelian karyawan" },
                        { value: "tamu", label: "Pembelian tamu" },
                      ]}
                      value={source}
                      onChange={(v) => {
                        setSource(v);
                        // Pembelian langsung tidak punya nama atau shift
                        if (v === "karyawan" || v === "tamu") {
                          setEmployee(null);
                          setPosition(null);
                          setShift(null);
                        }
                      }}
                      clearable
                    />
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
                      disabled={isPurchase}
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
                      disabled={isPurchase}
                    />
                  </>
                )}
              </Group>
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
              ) : (preview.data as AllowancePreview | DetailPreview).total_rows === 0 ? (
                <EmptyTable
                  headers={EMPTY_HEADERS[kind === "allowance" ? "allowance" : "detail"]}
                  height="max(320px, 50vh)"
                  minWidth={kind === "detail" ? 720 : 560}
                  message="Tidak ada data pada periode ini."
                />
              ) : kind === "allowance" ? (
                <AllowanceTable data={preview.data as AllowancePreview} />
              ) : (
                <DetailTable data={preview.data as DetailPreview} />
              )}
            </Stack>
          ) : null}
        </Paper>
      </Stack>
    </>
  );
}
