import { Alert, Button, Center, Group, Loader, Pagination, Select, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { notifications } from "@mantine/notifications";
import { IconSearch } from "@tabler/icons-react";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { EmployeeFormModal } from "../components/EmployeeFormModal";
import { ImportModal } from "../components/ImportModal";
import { api, errorMessage } from "../lib/api";
import type { Employee, Paginated, Shift } from "../lib/employeeTypes";

const PAGE_SIZE = 20;

export function Karyawan() {
  const queryClient = useQueryClient();
  const [searchInput, setSearchInput] = useState("");
  const [search] = useDebouncedValue(searchInput, 300);
  const [shift, setShift] = useState<string | null>(null);
  const [status, setStatus] = useState<string>("true");
  const [page, setPage] = useState(1);

  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Employee | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [deactivating, setDeactivating] = useState<Employee | null>(null);

  useEffect(() => setPage(1), [search]);

  const shifts = useQuery({
    queryKey: ["shifts"],
    queryFn: async () => (await api.get<Shift[]>("/shifts/")).data,
  });

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["employees", { search, shift, status, page }],
    queryFn: async () =>
      (
        await api.get<Paginated<Employee>>("/employees/", {
          params: {
            search: search || undefined,
            shift: shift || undefined,
            is_active: status === "all" ? undefined : status,
            page,
            page_size: PAGE_SIZE,
          },
        })
      ).data,
    placeholderData: keepPreviousData,
  });

  // Halaman yang diminta sudah tidak ada (mis. setelah data berkurang) -> kembali ke halaman 1
  useEffect(() => {
    if (isError && page > 1) setPage(1);
  }, [isError, page]);

  const done = (message: string) => {
    queryClient.invalidateQueries({ queryKey: ["employees"] });
    notifications.show({ color: "green", message });
  };
  const failed = (title: string) => (err: unknown) =>
    notifications.show({ color: "red", title, message: errorMessage(err) });

  const deactivate = useMutation({
    mutationFn: (e: Employee) => api.delete(`/employees/${e.id}/`),
    onSuccess: () => {
      setDeactivating(null);
      done("Karyawan dinonaktifkan.");
    },
    onError: failed("Gagal menonaktifkan"),
  });

  const activate = useMutation({
    mutationFn: (e: Employee) => api.patch(`/employees/${e.id}/`, { is_active: true }),
    onSuccess: () => done("Karyawan diaktifkan."),
    onError: failed("Gagal mengaktifkan"),
  });

  const openForm = (employee: Employee | null) => {
    setEditing(employee);
    setFormOpen(true);
  };

  const count = data?.count ?? 0;
  const pages = Math.max(1, Math.ceil(count / PAGE_SIZE));
  const filtered = Boolean(search || shift || status !== "true");

  return (
    <Stack gap="lg">
      <Group justify="space-between">
        <Title order={2}>Karyawan</Title>
        <Group>
          <Button variant="default" size="md" onClick={() => setImportOpen(true)}>
            Import Excel
          </Button>
          <Button size="md" onClick={() => openForm(null)}>
            Tambah karyawan
          </Button>
        </Group>
      </Group>

      <Group align="flex-end">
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
          w={150}
          allowDeselect={false}
          data={[
            { value: "true", label: "Aktif" },
            { value: "false", label: "Nonaktif" },
            { value: "all", label: "Semua status" },
          ]}
          value={status}
          onChange={(v) => {
            setStatus(v ?? "true");
            setPage(1);
          }}
        />
      </Group>

      {isLoading ? (
        <Center py="xl">
          <Loader />
        </Center>
      ) : isError && !data ? (
        <Alert color="red" title="Data karyawan tidak dapat dimuat">
          <Stack gap="sm" align="flex-start">
            <Text>{errorMessage(error)}</Text>
            <Button variant="default" size="md" onClick={() => refetch()}>
              Coba lagi
            </Button>
          </Stack>
        </Alert>
      ) : count === 0 ? (
        <Text c="dimmed" py="xl" ta="center">
          {filtered ? "Tidak ada karyawan yang cocok dengan pencarian." : "Belum ada karyawan. Tambahkan atau import dari Excel."}
        </Text>
      ) : (
        <>
          <Table.ScrollContainer minWidth={720}>
            <Table verticalSpacing="sm" highlightOnHover>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>NIP</Table.Th>
                  <Table.Th>Nama</Table.Th>
                  <Table.Th>Jabatan</Table.Th>
                  <Table.Th>Shift</Table.Th>
                  <Table.Th>Status</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data?.results.map((e) => (
                  <Table.Tr key={e.id}>
                    <Table.Td>{e.nip}</Table.Td>
                    <Table.Td fw={500}>{e.name}</Table.Td>
                    <Table.Td>{e.position_name}</Table.Td>
                    <Table.Td>{e.shift_name}</Table.Td>
                    <Table.Td>{e.is_active ? "Aktif" : <Text c="dimmed">Nonaktif</Text>}</Table.Td>
                    <Table.Td>
                      <Group gap="xs" justify="flex-end" wrap="nowrap">
                        <Button size="sm" variant="subtle" onClick={() => openForm(e)}>
                          Ubah
                        </Button>
                        {e.is_active ? (
                          <Button size="sm" variant="subtle" color="red" onClick={() => setDeactivating(e)}>
                            Nonaktifkan
                          </Button>
                        ) : (
                          <Button size="sm" variant="subtle" loading={activate.isPending && activate.variables?.id === e.id} onClick={() => activate.mutate(e)}>
                            Aktifkan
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
            <Text c="dimmed" size="sm">
              {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, count)} dari {count} karyawan
            </Text>
            {pages > 1 && <Pagination total={pages} value={page} onChange={setPage} />}
          </Group>
        </>
      )}

      <EmployeeFormModal opened={formOpen} employee={editing} onClose={() => setFormOpen(false)} />
      <ImportModal opened={importOpen} onClose={() => setImportOpen(false)} />
      <ConfirmDialog
        opened={deactivating !== null}
        title="Nonaktifkan karyawan"
        message={`Nonaktifkan ${deactivating?.name ?? ""}? Karyawan tidak bisa mengklaim kuota makan lagi, tetapi riwayatnya tetap tersimpan dan bisa diaktifkan kembali.`}
        confirmLabel="Nonaktifkan"
        loading={deactivate.isPending}
        onConfirm={() => deactivating && deactivate.mutate(deactivating)}
        onCancel={() => setDeactivating(null)}
      />
    </Stack>
  );
}
