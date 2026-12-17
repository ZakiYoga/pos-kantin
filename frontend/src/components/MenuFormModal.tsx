import { Alert, Button, FileInput, Group, Image, Modal, NumberInput, Select, Stack, TextInput } from "@mantine/core";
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

const MAX_IMAGE_SIZE = 2 * 1024 * 1024; // samakan dengan validator backend
const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

export function MenuFormModal({ opened, item, onClose }: Props) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [category, setCategory] = useState<string | null>("lauk");
  const [price, setPrice] = useState<number | string>("");
  const [image, setImage] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [removeImage, setRemoveImage] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [general, setGeneral] = useState<string | null>(null);

  useEffect(() => {
    if (!opened) return;
    setName(item?.name ?? "");
    setCategory(item?.category ?? "lauk");
    setPrice(item?.price ?? "");
    setImage(null);
    setRemoveImage(false);
    setErrors({});
    setGeneral(null);
  }, [opened, item]);

  // URL sementara untuk pratinjau file yang baru dipilih, dibebaskan setelah tidak dipakai
  useEffect(() => {
    if (!image) {
      setPreview(null);
      return;
    }
    const url = URL.createObjectURL(image);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [image]);

  const shownImage = preview ?? (removeImage ? null : item?.image);

  const changeImage = (file: File | null) => {
    let message = "";
    if (file && !IMAGE_TYPES.includes(file.type)) message = "Gunakan file JPG, PNG, atau WebP.";
    else if (file && file.size > MAX_IMAGE_SIZE) message = "Ukuran foto maksimal 2 MB.";
    setErrors((prev) => ({ ...prev, image: message }));
    setImage(message ? null : file);
    if (file && !message) setRemoveImage(false);
  };

  const save = useMutation({
    mutationFn: async () => {
      // FormData agar file bisa dikirim; axios mengatur Content-Type multipart sendiri
      const body = new FormData();
      body.append("name", name.trim());
      body.append("category", category ?? "lauk");
      body.append("price", String(price));
      // DRF menganggap boolean yang tidak dikirim lewat multipart sebagai false
      if (!item) body.append("is_active", "true");
      if (image) body.append("image", image);
      else if (removeImage) body.append("image", ""); // kosong = hapus foto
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
        <FileInput
          label="Foto menu (opsional)"
          description="JPG, PNG, atau WebP, maksimal 2 MB."
          placeholder="Pilih foto"
          accept={IMAGE_TYPES.join(",")}
          value={image}
          onChange={changeImage}
          error={errors.image}
          clearable
        />
        {shownImage && (
          <Stack gap="xs" align="flex-start">
            <Image src={shownImage} alt="Pratinjau foto menu" h={140} w="auto" fit="contain" radius="sm" />
            {!image && (
              <Button variant="subtle" color="red" size="compact-sm" onClick={() => setRemoveImage(true)}>
                Hapus foto
              </Button>
            )}
          </Stack>
        )}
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