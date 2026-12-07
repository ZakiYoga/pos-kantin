import { Alert, Button, Center, Group, Loader, Modal, Select, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconSearch } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { api, errorMessage } from "../lib/api";
import { fieldErrors } from "../lib/apiHelpers";
import type { Position } from "../lib/employeeTypes";

function PositionFormModal({ opened, position, onClose }: { opened: boolean; position: Position | null; onClose: () => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (opened) {
      setName(position?.name ?? "");
      setError(null);
    }
  }, [opened, position]);

  const save = useMutation({
    mutationFn: async () =>
      position ? api.patch(`/positions/${position.id}/`, { name: name.trim() }) : api.post("/positions/", { name: name.trim() }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["positions"] });
      notifications.show({ color: "green", message: position ? "Jabatan disimpan." : "Jabatan ditambahkan." });
      onClose();
    },
    onError: (err) => setError(fieldErrors(err).name ?? errorMessage(err)),
  });

  const submit = () => {
    if (!name.trim()) return setError("Nama jabatan wajib diisi.");
    save.mutate();
  };

  return (
    <Modal opened={opened} onClose={onClose} title={position ? "Ubah jabatan" : "Tambah jabatan"} centered>
      <Stack gap="md">
        <TextInput label="Nama jabatan" value={name} onChange={(e) => setName(e.currentTarget.value)} error={error} data-autofocus />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            Batal
          </Button>
          <Button onClick={submit} loading={save.isPending}>
            Simpan
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

export function Jabatan() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("true");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Position | null>(null);
  const [deactivating, setDeactivating] = useState<Position | null>(null);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["positions", "list", status],
    queryFn: async () =>
      (await api.get<Position[]>("/positions/", { params: { is_active: status === "all" ? undefined : status } })).data,
  });

  const done = (message: string) => {
    queryClient.invalidateQueries({ queryKey: ["positions"] });
    notifications.show({ color: "green", message });
  };

  const deactivate = useMutation({
    mutationFn: (p: Position) => api.delete(`/positions/${p.id}/`),
    onSuccess: () => {
      setDeactivating(null);
      done("Jabatan dinonaktifkan.");
    },
    onError: (err) => notifications.show({ color: "red", title: "Gagal menonaktifkan", message: errorMessage(err) }),
  });

  const activate = useMutation({
    mutationFn: (p: Position) => api.patch(`/positions/${p.id}/`, { is_active: true }),
    onSuccess: () => done("Jabatan diaktifkan."),
    onError: (err) => notifications.show({ color: "red", title: "Gagal mengaktifkan", message: errorMessage(err) }),
  });

  const rows = (data ?? []).filter((p) => p.name.toLowerCase().includes(search.trim().toLowerCase()));

  return (
    <Stack gap="lg" maw={720}>
      <Group justify="space-between">
        <Title order={2}>Jabatan</Title>
        <Button
          size="md"
          onClick={() => {
            setEditing(null);
            setFormOpen(true);
          }}
        >
          Tambah jabatan
        </Button>
      </Group>

      <Group>
        <TextInput
          size="md"
          w={280}
          placeholder="Cari jabatan"
          leftSection={<IconSearch size={16} stroke={1.5} />}
          value={search}
          onChange={(e) => setSearch(e.currentTarget.value)}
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
          onChange={(v) => setStatus(v ?? "true")}
        />
      </Group>

      {isLoading ? (
        <Center py="xl">
          <Loader />
        </Center>
      ) : isError ? (
        <Alert color="red" title="Data jabatan tidak dapat dimuat">
          <Stack gap="sm" align="flex-start">
            <Text>{errorMessage(error)}</Text>
            <Button variant="default" size="md" onClick={() => refetch()}>
              Coba lagi
            </Button>
          </Stack>
        </Alert>
      ) : rows.length === 0 ? (
        <Text c="dimmed" py="xl" ta="center">
          {search || status !== "true" ? "Tidak ada jabatan yang cocok." : "Belum ada jabatan. Tambahkan atau import karyawan dari Excel."}
        </Text>
      ) : (
        <Table verticalSpacing="sm" highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Nama jabatan</Table.Th>
              <Table.Th>Status</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {rows.map((p) => (
              <Table.Tr key={p.id}>
                <Table.Td fw={500}>{p.name}</Table.Td>
                <Table.Td>{p.is_active ? "Aktif" : <Text c="dimmed">Nonaktif</Text>}</Table.Td>
                <Table.Td>
                  <Group gap="xs" justify="flex-end" wrap="nowrap">
                    <Button
                      size="sm"
                      variant="subtle"
                      onClick={() => {
                        setEditing(p);
                        setFormOpen(true);
                      }}
                    >
                      Ubah
                    </Button>
                    {p.is_active ? (
                      <Button size="sm" variant="subtle" color="red" onClick={() => setDeactivating(p)}>
                        Nonaktifkan
                      </Button>
                    ) : (
                      <Button size="sm" variant="subtle" loading={activate.isPending && activate.variables?.id === p.id} onClick={() => activate.mutate(p)}>
                        Aktifkan
                      </Button>
                    )}
                  </Group>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}

      <PositionFormModal opened={formOpen} position={editing} onClose={() => setFormOpen(false)} />
      <ConfirmDialog
        opened={deactivating !== null}
        title="Nonaktifkan jabatan"
        message={`Nonaktifkan jabatan ${deactivating?.name ?? ""}? Jabatan tidak muncul lagi di pilihan, tetapi karyawan yang sudah memakainya tidak berubah.`}
        confirmLabel="Nonaktifkan"
        loading={deactivate.isPending}
        onConfirm={() => deactivating && deactivate.mutate(deactivating)}
        onCancel={() => setDeactivating(null)}
      />
    </Stack>
  );
}
