import { DragDropContext, Draggable, Droppable, type DropResult } from "@hello-pangea/dnd";
import { ActionIcon, Alert, Button, Center, Group, Image, Loader, Select, Stack, Switch, Table, Text, TextInput, Title, Tooltip } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { IconEdit, IconGripVertical, IconSearch } from "@tabler/icons-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { MenuFormModal } from "../components/MenuFormModal";
import { api, errorMessage } from "../lib/api";
import { rupiah } from "../lib/format";
import { categoryLabel, CATEGORY_OPTIONS, type MenuItem } from "../lib/menuApi";

// Lebar kolom tetap agar baris tidak menyusut saat diseret; kolom Nama mengisi sisanya
const W = { grip: 60, category: 130, price: 130, active: 90, action: 64 };

export function Menu() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<string | null>(null);
  const [status, setStatus] = useState("all");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<MenuItem | null>(null);
  const [localItems, setLocalItems] = useState<MenuItem[] | null>(null);

  const queryKey = ["menu", { search, category, status }];
  const filtered = Boolean(search.trim() || category || status !== "all");

  // Daftar menu kecil, jadi diambil sekaligus; pencarian dan filter dilakukan di server
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey,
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

  const reorder = useMutation({
    mutationFn: (items: MenuItem[]) => api.post("/menu/reorder/", { ids: items.map((m) => m.id) }),
    onError: (err) => notifications.show({ color: "red", title: "Gagal menyimpan urutan", message: errorMessage(err) }),
    onSettled: async () => {
      await queryClient.invalidateQueries({ queryKey: ["menu"] });
      setLocalItems(null); // kembali memakai data server setelah dimuat ulang
    },
  });

  const rows = localItems ?? data;

  const onDragEnd = ({ source, destination }: DropResult) => {
    if (!rows || !destination || destination.index === source.index) return;
    const items = [...rows];
    const [moved] = items.splice(source.index, 1);
    items.splice(destination.index, 0, moved);
    setLocalItems(items); // langsung, tanpa jeda
    reorder.mutate(items);
  };

  const openForm = (item: MenuItem | null) => {
    setEditing(item);
    setFormOpen(true);
  };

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

      <Text size="sm" c="dimmed">
        {filtered ? "Kosongkan pencarian dan filter untuk mengubah urutan menu." : "Seret ikon di kiri untuk mengatur urutan tampil di kasir."}
      </Text>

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
        <Table.ScrollContainer minWidth={720}>
          <DragDropContext onDragEnd={onDragEnd}>
            <Table verticalSpacing="md" highlightOnHover layout="fixed">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th w={W.grip} />
                  <Table.Th>Nama</Table.Th>
                  <Table.Th w={W.category}>Kategori</Table.Th>
                  <Table.Th w={W.price} ta="right">Harga</Table.Th>
                  <Table.Th w={W.active} ta="center">Aktif</Table.Th>
                  <Table.Th w={W.action} ta="center">Aksi</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Droppable droppableId="menu">
                {(drop) => (
                  <Table.Tbody ref={drop.innerRef} {...drop.droppableProps}>
                    {rows?.map((m, index) => (
                      <Draggable key={m.id} draggableId={String(m.id)} index={index} isDragDisabled={filtered || reorder.isPending}>
                        {(drag, snapshot) => (
                          <Table.Tr
                            ref={drag.innerRef}
                            {...drag.draggableProps}
                            c={m.is_active ? undefined : "dimmed"}
                            bg={snapshot.isDragging ? "var(--mantine-color-body)" : undefined}
                            style={{ ...drag.draggableProps.style, ...(snapshot.isDragging ? { display: "table", tableLayout: "fixed" } : {}) }}
                          >
                            <Table.Td w={W.grip}>
                              <Center
                                {...drag.dragHandleProps}
                                w={44}
                                h={44}
                                aria-label={`Pindahkan ${m.name}`}
                                style={{ cursor: filtered ? "default" : "grab", opacity: filtered ? 0.3 : 1 }}
                              >
                                <IconGripVertical size={20} />
                              </Center>
                            </Table.Td>
                            <Table.Td fw={500}>
                              <Group gap="sm" wrap="nowrap">
                                {m.image && <Image src={m.image} alt="" w={48} h={48} fit="cover" radius="sm" />}
                                {m.name}
                              </Group>
                            </Table.Td>
                            <Table.Td w={W.category}>{categoryLabel(m.category)}</Table.Td>
                            <Table.Td w={W.price} ta="right">{rupiah(m.price)}</Table.Td>
                            <Table.Td w={W.active}>
                              <Center>
                                <Switch
                                  styles={{ track: { transition: "none" }, thumb: { transition: "none" } }} size="lg"
                                  aria-label={`Aktifkan ${m.name}`}
                                  checked={m.is_active}
                                  disabled={toggle.isPending && toggle.variables?.item.id === m.id}
                                  onChange={(e) => toggle.mutate({ item: m, active: e.currentTarget.checked })}
                                />
                              </Center>
                            </Table.Td>
                            <Table.Td w={W.action}>
                              <Center>
                                <Tooltip label="Ubah">
                                  <ActionIcon variant="subtle" size="lg" aria-label="Ubah" onClick={() => openForm(m)}>
                                    <IconEdit size={20} />
                                  </ActionIcon>
                                </Tooltip>
                              </Center>
                            </Table.Td>
                          </Table.Tr>
                        )}
                      </Draggable>
                    ))}
                    {drop.placeholder}
                  </Table.Tbody>
                )}
              </Droppable>
            </Table>
          </DragDropContext>
        </Table.ScrollContainer>
      )}

      <MenuFormModal opened={formOpen} item={editing} onClose={() => setFormOpen(false)} />
    </Stack>
  );
}