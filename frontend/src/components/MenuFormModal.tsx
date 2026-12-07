import { Alert, Button, Group, Modal, NumberInput, Select, Stack, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { fieldErrors } from "../lib/apiHelpers";
import { CATEGORY_OPTIONS, type MenuItem } from "../lib/menuApi";

interface Props {
  opened: boolean;
  item: MenuItem | null; // null = tambah baru
  onClose: () => void;
}

export function MenuFormModal({ opened, item, onClose }: Props) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [category, setCategory] = useState<string | null>("lauk");
  const [price, setPrice] = useState<number | string>("");
  const [sortOrder, setSortOrder] = useState<number | string>("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [general, setGeneral] = useState<string | null>(null);

  useEffect(() => {
    if (!opened) return;
    setName(item?.name ?? "");
    setCategory(item?.category ?? "lauk");
    setPrice(item?.price ?? "");
    setSortOrder(item?.sort_order ?? "");
    setErrors({});
    setGeneral(null);
  }, [opened, item]);

  const save = useMutation({
    mutationFn: async () => {
      const body: Record<string, unknown> = { name: name.trim(), category, price: Number(price) };
      if (sortOrder !== "") body.sort_order = Number(sortOrder); // kosong = otomatis di urutan terakhir
      return item ? api.patch(`/menu/${item.id}/`, body) : api.post("/menu/", body);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["menu"] });
      notifications.show({ color: "green", message: item ? "Menu disimpan." : "Menu ditambahkan." });
      onClose();
    },
    onError: (err) => {
      const fe = fieldErrors(err);
      setErrors(fe);
      setGeneral(Object.keys(fe).length ? null : errorMessage(err));
    },
  });

  const submit = () => {
    const required: Record<string, string> = {};
    if (!name.trim()) required.name = "Nama menu wajib diisi.";
    if (typeof price !== "number" || price < 1) required.price = "Isi harga dengan angka lebih dari 0.";
    setErrors(required);
    setGeneral(null);
    if (Object.keys(required).length === 0) save.mutate();
  };

  return (
    <Modal opened={opened} onClose={onClose} title={item ? "Ubah menu" : "Tambah menu"} centered>
      <Stack gap="md">
        {general && (
          <Alert color="red" variant="light">
            {general}
          </Alert>
        )}
        <TextInput label="Nama menu" value={name} onChange={(e) => setName(e.currentTarget.value)} error={errors.name} data-autofocus />
        <Select size="lg" label="Kategori" data={CATEGORY_OPTIONS} value={category} onChange={setCategory} allowDeselect={false} error={errors.category} />
        <NumberInput
          label="Harga"
          value={price}
          onChange={setPrice}
          prefix="Rp "
          thousandSeparator="."
          decimalSeparator=","
          allowNegative={false}
          allowDecimal={false}
          min={1}
          error={errors.price}
        />
        <NumberInput
          label="Urutan tampil (opsional)"
          description="Angka kecil tampil lebih dulu. Kosongkan untuk menaruh di urutan terakhir."
          value={sortOrder}
          onChange={setSortOrder}
          allowNegative={false}
          allowDecimal={false}
          min={0}
          error={errors.sort_order}
        />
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
