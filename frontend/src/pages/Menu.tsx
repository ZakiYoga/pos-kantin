import { Alert, Button, Center, Group, Loader, Select, Stack, Switch, Table, Text, TextInput, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconSearch } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, errorMessage } from "../lib/api";
import { rupiah } from "../lib/format";
import { categoryLabel, CATEGORY_OPTIONS, type MenuItem } from "../lib/menuApi";
import { MenuFormModal } from "../components/MenuFormModal";

export function Menu() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<string | null>(null);
  const [status, setStatus] = useState("all");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<MenuItem | null>(null);

  // Daftar menu kecil, jadi diambil sekaligus; pencarian dan filter dilakukan di server
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["menu", { search, category, status }],
    queryFn: async () =>
      (
        await api.get<MenuItem[]>("/menu/", {
          params: { search: search.trim() || undefined, category: category || undefined, is_active: status === "all" ? undefined : status },
        })
      ).data,
  });

  const toggle = useMutation({
    mutationFn: (v: { item: MenuItem; active: boolean }) => api.patch(`/menu/${v.item.id}/`, { is_active: v.active }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["menu"] }),
    onError: (err) => notifications.show({ color: "red", title: "Gagal mengubah status menu", message: errorMessage(err) }),
  });

  const openForm = (item: MenuItem | null) => {
    setEditing(item);
    setFormOpen(true);
  };

  const filtered = Boolean(search.trim() || category || status !== "all");

  return (
    <Stack gap="lg">
      <Group justify="space-between">
        <Title order={2}>Menu</Title>
        <Button onClick={() => openForm(null)}>Tambah menu</Button>
      </Group>

      <Group>
        <TextInput
          size="lg"
          w={260}
          placeholder="Cari menu"
          leftSection={<IconSearch size={16} stroke={1.5} />}
          value={search}
          onChange={(e) => setSearch(e.currentTarget.value)}
        />
        <Select size="lg" w={190} placeholder="Semua kategori" data={CATEGORY_OPTIONS} value={category} onChange={setCategory} clearable />
        <Select
          size="lg"
          w={190}
          allowDeselect={false}
          data={[
            { value: "all", label: "Semua status" },
            { value: "true", label: "Aktif" },
            { value: "false", label: "Nonaktif" },
          ]}
          value={status}
          onChange={(v) => setStatus(v ?? "all")}
        />
      </Group>

      {isLoading ? (
        <Center py="xl">
          <Loader />
        </Center>
      ) : isError ? (
        <Alert color="red" title="Menu tidak dapat dimuat">
          <Stack gap="sm" align="flex-start">
            <Text>{errorMessage(error)}</Text>
            <Button variant="default" onClick={() => refetch()}>
              Coba lagi
            </Button>
          </Stack>
        </Alert>
      ) : data && data.length === 0 ? (
        <Text c="dimmed" py="xl" ta="center">
          {filtered ? "Tidak ada menu yang cocok." : "Belum ada menu. Klik Tambah menu untuk mulai."}
        </Text>
      ) : (
        <Table.ScrollContainer minWidth={560}>
          <Table verticalSpacing="md" highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Nama</Table.Th>
                <Table.Th>Kategori</Table.Th>
                <Table.Th ta="right">Harga</Table.Th>
                <Table.Th ta="center">Aktif</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data?.map((m) => (
                <Table.Tr key={m.id} c={m.is_active ? undefined : "dimmed"}>
                  <Table.Td fw={500}>{m.name}</Table.Td>
                  <Table.Td>{categoryLabel(m.category)}</Table.Td>
                  <Table.Td ta="right">{rupiah(m.price)}</Table.Td>
                  <Table.Td>
                    <Center>
                      <Switch
                        size="lg"
                        aria-label={`Aktifkan ${m.name}`}
                        checked={m.is_active}
                        disabled={toggle.isPending && toggle.variables?.item.id === m.id}
                        onChange={(e) => toggle.mutate({ item: m, active: e.currentTarget.checked })}
                      />
                    </Center>
                  </Table.Td>
                  <Table.Td>
                    <Group justify="flex-end">
                      <Button variant="subtle" onClick={() => openForm(m)}>
                        Ubah
                      </Button>
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}

      <MenuFormModal opened={formOpen} item={editing} onClose={() => setFormOpen(false)} />
    </Stack>
  );
}
