import { Alert, Button, Group, Modal, Select, Stack, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { fieldErrors } from "../lib/apiHelpers";
import type { Employee, Position, Shift } from "../lib/employeeTypes";

interface Props {
  opened: boolean;
  employee: Employee | null; // null = tambah baru
  onClose: () => void;
}

const empty = { nik: "", name: "", position: "", shift: "", department: "" };

export function EmployeeFormModal({ opened, employee, onClose }: Props) {
  const queryClient = useQueryClient();
  const [values, setValues] = useState(empty);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [general, setGeneral] = useState<string | null>(null);

  const positions = useQuery({
    queryKey: ["positions", "active"],
    queryFn: async () => (await api.get<Position[]>("/positions/", { params: { is_active: true } })).data,
    enabled: opened,
  });
  const shifts = useQuery({
    queryKey: ["shifts"],
    queryFn: async () => (await api.get<Shift[]>("/shifts/")).data,
    enabled: opened,
  });

  useEffect(() => {
    if (!opened) return;
    setErrors({});
    setGeneral(null);
    setValues(
      employee
        ? {
            nik: employee.nik,
            name: employee.name,
            position: String(employee.position),
            shift: String(employee.shift),
            department: employee.department,
          }
        : empty,
    );
  }, [opened, employee]);

  const positionOptions = (positions.data ?? []).map((p) => ({ value: String(p.id), label: p.name }));
  // Jabatan karyawan yang sudah nonaktif tetap tampil agar form bisa dibuka
  if (employee && !positionOptions.some((o) => o.value === String(employee.position))) {
    positionOptions.push({ value: String(employee.position), label: `${employee.position_name} (nonaktif)` });
  }
  const shiftOptions = (shifts.data ?? []).map((s) => ({ value: String(s.id), label: s.name }));

  const save = useMutation({
    mutationFn: async () => {
      const body = {
        nik: values.nik.trim(),
        name: values.name.trim(),
        position: Number(values.position),
        shift: Number(values.shift),
        department: values.department.trim(),
      };
      return employee ? api.patch(`/employees/${employee.id}/`, body) : api.post("/employees/", body);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["employees"] });
      notifications.show({ color: "green", message: employee ? "Data karyawan disimpan." : "Karyawan ditambahkan." });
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
    if (!values.nik.trim()) required.nik = "NIK wajib diisi.";
    if (!values.name.trim()) required.name = "Nama wajib diisi.";
    if (!values.position) required.position = "Pilih jabatan.";
    if (!values.shift) required.shift = "Pilih shift.";
    setErrors(required);
    setGeneral(null);
    if (Object.keys(required).length === 0) save.mutate();
  };

  const set = (key: keyof typeof empty) => (value: string | null) => setValues((v) => ({ ...v, [key]: value ?? "" }));

  return (
    <Modal opened={opened} onClose={onClose} title={employee ? "Ubah karyawan" : "Tambah karyawan"} centered>
      <Stack gap="md">
        {general && (
          <Alert color="red" variant="light">
            {general}
          </Alert>
        )}
        <TextInput label="NIK" value={values.nik} onChange={(e) => set("nik")(e.currentTarget.value)} error={errors.nik} data-autofocus />
        <TextInput label="Nama" value={values.name} onChange={(e) => set("name")(e.currentTarget.value)} error={errors.name} />
        <Select
          size="lg"
          label="Jabatan"
          placeholder="Pilih jabatan"
          data={positionOptions}
          value={values.position || null}
          onChange={set("position")}
          error={errors.position}
          searchable
          nothingFoundMessage="Jabatan tidak ditemukan"
        />
        <Select
          size="lg"
          label="Shift"
          placeholder="Pilih shift"
          data={shiftOptions}
          value={values.shift || null}
          onChange={set("shift")}
          error={errors.shift}
        />
        <TextInput
          label="Departemen (opsional)"
          value={values.department}
          onChange={(e) => set("department")(e.currentTarget.value)}
          error={errors.department}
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
