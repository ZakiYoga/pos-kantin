import { Alert, Button, Center, Checkbox, Group, Loader, Pagination, Select, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { notifications } from "@mantine/notifications";
import { IconSearch } from "@tabler/icons-react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { BarcodePreviewModal } from "../components/BarcodePreviewModal";
import { ReissueModal } from "../components/ReissueModal";
import { api, errorMessage } from "../lib/api";
import { downloadCardsPdf, LAYOUT_OPTIONS, MAX_PRINT, type BarcodeEmployee } from "../lib/barcodeApi";
import type { Paginated, Shift } from "../lib/employeeTypes";

const PAGE_SIZE = 20;

export function Barcode() {
  const queryClient = useQueryClient();
  const [searchInput, setSearchInput] = useState("");
  const [search] = useDebouncedValue(searchInput, 300);
  const [shift, setShift] = useState<string | null>(null);
  const [onlyMissing, setOnlyMissing] = useState("all");
  const [page, setPage] = useState(1);
  const [layout, setLayout] = useState("card");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [preview, setPreview] = useState<BarcodeEmployee | null>(null);
  const [reissueTarget, setReissueTarget] = useState<BarcodeEmployee | null>(null);

  useEffect(() => setPage(1), [search]);

  const filters = {
    search: search || undefined,
    shift: shift || undefined,
    missing: onlyMissing === "missing" ? "true" : undefined,
  };

  const shifts = useQuery({
    queryKey: ["shifts"],
    queryFn: async () => (await api.get<Shift[]>("/shifts/")).data,
  });

  const list = useQuery({
    queryKey: ["barcodes", "list", filters, page],
    queryFn: async () =>
      (await api.get<Paginated<BarcodeEmployee>>("/barcodes/", { params: { ...filters, page, page_size: PAGE_SIZE } })).data,
    placeholderData: keepPreviousData,
  });

  const missingCount = useQuery({
    queryKey: ["barcodes", "missing-count"],
    queryFn: async () => (await api.get<Paginated<BarcodeEmployee>>("/barcodes/", { params: { missing: "true", page_size: 1 } })).data.count,
  });

  useEffect(() => {
    if (list.isError && page > 1) setPage(1);
  }, [list.isError, page]);

  const generate = useMutation({
    mutationFn: async () => (await api.post<{ created: number }>("/barcodes/generate-missing/")).data,
    onSuccess: (data) => {
      queryClient.invalidateQueries({ queryKey: ["barcodes"] });
      notifications.show({ color: "green", message: `${data.created} barcode dibuat.` });
    },
    onError: (err) => notifications.show({ color: "red", title: "Gagal membuat barcode", message: errorMessage(err) }),
  });

  const download = useMutation({
    mutationFn: (ids: number[]) => downloadCardsPdf(ids, layout),
    onError: (err: Error) => notifications.show({ color: "red", title: "Gagal mengunduh PDF", message: err.message }),
  });

  const selectAllResults = useMutation({
    mutationFn: async () => (await api.get<Paginated<BarcodeEmployee>>("/barcodes/", { params: { ...filters, page_size: MAX_PRINT } })).data,
    onSuccess: (data) => {
      const ids = data.results.filter((r) => r.has_barcode).map((r) => r.id);
      setSelected(new Set(ids));
      if (data.count > MAX_PRINT) {
        notifications.show({ color: "yellow", message: `Maksimal ${MAX_PRINT} karyawan per cetak. ${MAX_PRINT} pertama dipilih.` });
      }
    },
    onError: (err) => notifications.show({ color: "red", title: "Gagal memilih", message: errorMessage(err) }),
  });

  const rows = list.data?.results ?? [];
  const selectable = rows.filter((r) => r.has_barcode);
  const pageAllSelected = selectable.length > 0 && selectable.every((r) => selected.has(r.id));
  const pageSomeSelected = selectable.some((r) => selected.has(r.id));
  const count = list.data?.count ?? 0;
  const pages = Math.max(1, Math.ceil(count / PAGE_SIZE));

  const toggle = (id: number, checked: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (checked) next.add(id);
      else next.delete(id);
      return next;
    });

  const togglePage = (checked: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      selectable.forEach((r) => (checked ? next.add(r.id) : next.delete(r.id)));
      return next;
    });

  const filtered = Boolean(search || shift || onlyMissing !== "all");

  return (
    <Stack gap="lg">
      <Group justify="space-between">
        <Title order={2}>Barcode</Title>
        <Group>
          <Select size="md" w={210} allowDeselect={false} aria-label="Ukuran cetak" data={LAYOUT_OPTIONS} value={layout} onChange={(v) => setLayout(v ?? "card")} />
          <Button size="md" disabled={selected.size === 0} loading={download.isPending && download.variables?.length !== 1} onClick={() => download.mutate([...selected])}>
            Unduh PDF{selected.size > 0 ? ` (${selected.size})` : ""}
          </Button>
        </Group>
      </Group>

      {(missingCount.data ?? 0) > 0 && (
        <Alert color="brand" variant="light">
          <Group justify="space-between">
            <Text>{missingCount.data} karyawan aktif belum punya barcode.</Text>
            <Button variant="default" size="md" loading={generate.isPending} onClick={() => generate.mutate()}>
              Buat barcode
            </Button>
          </Group>
        </Alert>
      )}

      <Group>
        <TextInput
          size="md"
          w={280}
          placeholder="Cari nama atau NIP"
          leftSection={<IconSearch size={16} stroke={1.5} />}
          value={searchInput}
          onChange={(e) => setSearchInput(e.currentTarget.value)}
        />
        <Select
          size="md"
          w={170}
          placeholder="Semua shift"
          data={(shifts.data ?? []).map((s) => ({ value: String(s.id), label: s.name }))}
          value={shift}
          onChange={(v) => {
            setShift(v);
            setPage(1);
          }}
          clearable
        />
        <Select
          size="md"
          w={220}
          allowDeselect={false}
          data={[
            { value: "all", label: "Semua karyawan aktif" },
            { value: "missing", label: "Belum punya barcode" },
          ]}
          value={onlyMissing}
          onChange={(v) => {
            setOnlyMissing(v ?? "all");
            setPage(1);
          }}
        />
      </Group>

      {selected.size > 0 && (
        <Group gap="sm">
          <Text>{selected.size} dipilih</Text>
          <Button variant="subtle" size="sm" onClick={() => setSelected(new Set())}>
            Kosongkan
          </Button>
        </Group>
      )}

      {list.isLoading ? (
        <Center py="xl">
          <Loader />
        </Center>
      ) : list.isError && !list.data ? (
        <Alert color="red" title="Data barcode tidak dapat dimuat">
          <Stack gap="sm" align="flex-start">
            <Text>{errorMessage(list.error)}</Text>
            <Button variant="default" size="md" onClick={() => list.refetch()}>
              Coba lagi
            </Button>
          </Stack>
        </Alert>
      ) : count === 0 ? (
        <Text c="dimmed" py="xl" ta="center">
          {filtered ? "Tidak ada karyawan yang cocok." : "Belum ada karyawan aktif. Tambahkan karyawan terlebih dahulu."}
        </Text>
      ) : (
        <>
          <Table.ScrollContainer minWidth={900}>
            <Table verticalSpacing="sm" highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th w={40}>
                    <Checkbox aria-label="Pilih semua di halaman ini" checked={pageAllSelected} indeterminate={!pageAllSelected && pageSomeSelected} disabled={selectable.length === 0} onChange={(e) => togglePage(e.currentTarget.checked)} />
                  </Table.Th>
                  <Table.Th>NIP</Table.Th>
                  <Table.Th>Nama</Table.Th>
                  <Table.Th>Jabatan</Table.Th>
                  <Table.Th>Departemen</Table.Th>
                  <Table.Th>Shift</Table.Th>
                  <Table.Th>Barcode</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {rows.map((r) => (
                  <Table.Tr key={r.id}>
                    <Table.Td>
                      <Checkbox aria-label={`Pilih ${r.name}`} checked={selected.has(r.id)} disabled={!r.has_barcode} onChange={(e) => toggle(r.id, e.currentTarget.checked)} />
                    </Table.Td>
                    <Table.Td>{r.nip}</Table.Td>
                    <Table.Td fw={500}>{r.name}</Table.Td>
                    <Table.Td>{r.position_name}</Table.Td>
                    <Table.Td>{r.department || <Text c="dimmed">-</Text>}</Table.Td>
                    <Table.Td>{r.shift_name}</Table.Td>
                    <Table.Td>{r.has_barcode ? "Ada" : <Text c="dimmed">Belum ada</Text>}</Table.Td>
                    <Table.Td>
                      <Group gap="xs" justify="flex-end" wrap="nowrap">
                        <Button size="sm" variant="subtle" disabled={!r.has_barcode} onClick={() => setPreview(r)}>
                          Pratinjau
                        </Button>
                        <Button size="sm" variant="subtle" disabled={!r.has_barcode} loading={download.isPending && download.variables?.length === 1 && download.variables[0] === r.id} onClick={() => download.mutate([r.id])}>
                          Cetak ulang
                        </Button>
                        {r.has_barcode && (
                          <Button size="sm" variant="subtle" color="red" onClick={() => setReissueTarget(r)}>
                            Kode baru
                          </Button>
                        )}
                      </Group>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
          <Group justify="space-between">
            <Group gap="sm">
              <Text c="dimmed" size="sm">
                {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, count)} dari {count} karyawan
              </Text>
              {count > rows.length && (
                <Button variant="subtle" size="sm" loading={selectAllResults.isPending} onClick={() => selectAllResults.mutate()}>
                  Pilih semua {count} hasil
                </Button>
              )}
            </Group>
            {pages > 1 && <Pagination total={pages} value={page} onChange={setPage} />}
          </Group>
        </>
      )}

      <BarcodePreviewModal employee={preview} onClose={() => setPreview(null)} />
      <ReissueModal employee={reissueTarget} layout={layout} onClose={() => setReissueTarget(null)} />
    </Stack>
  );
}
