import { Alert, Button, Group, Loader, NumberInput, Paper, SegmentedControl, Select, Stack, Switch, Text, Title } from "@mantine/core";
import { TimeInput } from "@mantine/dates";
import { notifications } from "@mantine/notifications";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, errorMessage } from "../lib/api";
import { fieldErrors } from "../lib/apiHelpers";
import type { Shift } from "../lib/employeeTypes";
import type { AppSetting } from "../lib/types";

const ALLOWANCE = "DAILY_ALLOWANCE";
const AUTO_LOGOUT = "auto_logout_menit";
const SINGLE_TABLET = "mode_satu_tablet";
const BOX_MENU = "menu_box_makan";
const SHIFT_BOX = "shift_box_ids";
const SIGNATURE = "wajib_tanda_tangan";
// Endpoint daftar menu; sesuaikan jika berbeda di proyek Anda.
const MENU_ENDPOINT = "/menu/";

type MenuOption = { id: number; name: string; price: number; is_active: boolean };
type SettingValue = number | boolean | number[];
// dilayani = scan lalu petugas menghitung lauk; box = scan langsung box makan; nonaktif = tidak bisa scan
type Mode = "dilayani" | "box" | "nonaktif";

const MODE_HELP: Record<Mode, string> = {
  dilayani: "Karyawan scan, petugas menghitung lauk di kasir, lalu tanda tangan. Box makan dipilih sebagai menu biasa.",
  box: "Karyawan cukup scan pada jam shift-nya: langsung berisi satu box makan, lalu tanda tangan.",
  nonaktif: "Karyawan shift ini tidak bisa scan.",
};

function modeOf(shift: Shift, boxIds: number[]): Mode {
  return boxIds.includes(shift.id) ? "box" : shift.is_active ? "dilayani" : "nonaktif";
}

function IntSetting({ setting, prefix, suffix, min, onSave, saving }: { setting: AppSetting; prefix?: string; suffix?: string; min: number; onSave: (v: number) => void; saving: boolean }) {
  const [value, setValue] = useState<number | string>(setting.value as number);
  useEffect(() => setValue(setting.value as number), [setting.value]);
  const numeric = typeof value === "number" ? value : NaN;
  const canSave = Number.isInteger(numeric) && numeric >= min && numeric !== setting.value;
  return (
    <Paper withBorder p="lg">
      <Stack gap="md">
        <NumberInput
          label={setting.label}
          description={setting.description}
          value={value}
          onChange={setValue}
          prefix={prefix}
          suffix={suffix}
          thousandSeparator="."
          decimalSeparator=","
          allowNegative={false}
          allowDecimal={false}
          min={min}
        />
        <Group>
          <Button onClick={() => onSave(numeric)} disabled={!canSave} loading={saving}>
            Simpan
          </Button>
        </Group>
      </Stack>
    </Paper>
  );
}

function BoxMenuSetting({ setting, saving, onSave }: { setting: AppSetting; saving: boolean; onSave: (v: number) => void }) {
  const menus = useQuery({
    queryKey: ["menu", "pengaturan"],
    queryFn: async () => {
      const d = (await api.get<MenuOption[] | { results: MenuOption[] }>(MENU_ENDPOINT)).data;
      return Array.isArray(d) ? d : d.results;
    },
  });
  const current = setting.value as number;
  const data = (menus.data ?? [])
    .filter((m) => m.is_active || m.id === current)
    .map((m) => ({ value: String(m.id), label: `${m.name} (Rp ${m.price.toLocaleString("id-ID")})` }));
  // Menu tersimpan sudah dihapus atau daftar belum termuat: tetap tampilkan pilihannya
  if (current && !data.some((d) => d.value === String(current))) data.push({ value: String(current), label: `Menu #${current}` });
  return (
    <Paper withBorder p="lg">
      <Select
        label={setting.label}
        description={setting.description}
        placeholder="Pilih menu"
        data={data}
        value={current ? String(current) : null}
        onChange={(v) => v && onSave(Number(v))}
        disabled={saving || menus.isLoading}
        searchable
        nothingFoundMessage="Menu tidak ditemukan"
      />
      {menus.isError && (
        <Text c="red.7" size="sm" mt="xs">
          {errorMessage(menus.error)}
        </Text>
      )}
    </Paper>
  );
}

function ShiftRow({ shift, mode, onlyActive, modeSaving, onChangeMode }: { shift: Shift; mode: Mode; onlyActive: boolean; modeSaving: boolean; onChangeMode: (mode: Mode) => void }) {
  const queryClient = useQueryClient();
  const [start, setStart] = useState(shift.start_time.slice(0, 5));
  const [end, setEnd] = useState(shift.end_time.slice(0, 5));
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setStart(shift.start_time.slice(0, 5));
    setEnd(shift.end_time.slice(0, 5));
  }, [shift.start_time, shift.end_time]);

  const saveTimes = useMutation({
    mutationFn: () => api.patch(`/shifts/${shift.id}/`, { start_time: start, end_time: end }),
    onSuccess: () => {
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["shifts"] });
      notifications.show({ color: "green", message: `Jam shift ${shift.name} disimpan.` });
    },
    onError: (err) => {
      const f = fieldErrors(err);
      setError(f.end_time ?? f.start_time ?? errorMessage(err));
    },
  });
  const changed = start !== shift.start_time.slice(0, 5) || end !== shift.end_time.slice(0, 5);
  const lastActive = onlyActive && mode === "dilayani";

  return (
    <Paper withBorder p="md">
      <Stack gap="sm">
        <Group justify="space-between" align="flex-start" wrap="wrap">
          <Text fw={600}>Shift {shift.name}</Text>
          <SegmentedControl
            value={mode}
            disabled={modeSaving}
            onChange={(v) => onChangeMode(v as Mode)}
            data={[
              { value: "dilayani", label: "Dilayani kantin" },
              { value: "box", label: "Box makan otomatis", disabled: lastActive },
              { value: "nonaktif", label: "Nonaktif", disabled: lastActive },
            ]}
          />
        </Group>
        <Text size="sm" c="dimmed">
          {MODE_HELP[mode]}
          {lastActive ? " Minimal satu shift harus dilayani kantin." : ""}
        </Text>
        <Group align="flex-end" wrap="wrap">
          <TimeInput size="lg" label="Mulai" value={start} onChange={(e) => setStart(e.currentTarget.value)} />
          <TimeInput size="lg" label="Selesai" value={end} onChange={(e) => setEnd(e.currentTarget.value)} error={error} />
          <Button variant="default" disabled={!changed || !start || !end} loading={saveTimes.isPending} onClick={() => saveTimes.mutate()}>
            Simpan jam
          </Button>
        </Group>
      </Stack>
    </Paper>
  );
}

export function Pengaturan() {
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: async () => (await api.get<AppSetting[]>("/settings/")).data });
  const shifts = useQuery({ queryKey: ["shifts"], queryFn: async () => (await api.get<Shift[]>("/shifts/")).data });

  const save = useMutation({
    mutationFn: async (v: { key: string; value: SettingValue }) => (await api.patch<AppSetting>(`/settings/${v.key}/`, { value: v.value })).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      queryClient.invalidateQueries({ queryKey: ["kasir", "config"] });
      notifications.show({ color: "green", message: "Pengaturan disimpan." });
    },
    onError: (err) => notifications.show({ color: "red", title: "Gagal menyimpan", message: errorMessage(err) }),
  });

  // Ubah mode shift: status aktif dan daftar box diubah bersamaan agar tidak pernah keduanya sekaligus
  const changeMode = useMutation({
    mutationFn: async (v: { shift: Shift; mode: Mode; boxIds: number[] }) => {
      const next = v.mode === "box" ? Array.from(new Set([...v.boxIds, v.shift.id])) : v.boxIds.filter((i) => i !== v.shift.id);
      const same = next.length === v.boxIds.length && next.every((i) => v.boxIds.includes(i));
      if (!same) await api.patch(`/settings/${SHIFT_BOX}/`, { value: next });
      await api.patch(`/shifts/${v.shift.id}/`, { is_active: v.mode === "dilayani" });
    },
    onSuccess: (_, v) => notifications.show({ color: "green", message: `Shift ${v.shift.name} disimpan.` }),
    onError: (err) => notifications.show({ color: "red", title: "Gagal menyimpan", message: errorMessage(err) }),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["shifts"] });
      queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
  });

  if (settings.isLoading) return <Loader />;
  const find = (key: string) => settings.data?.find((s) => s.key === key);
  const allowance = find(ALLOWANCE);
  const autoLogout = find(AUTO_LOGOUT);
  const singleTablet = find(SINGLE_TABLET);
  const boxMenu = find(BOX_MENU);
  const boxShifts = find(SHIFT_BOX);
  const boxIds = (boxShifts?.value as number[] | undefined) ?? [];
  const signature = find(SIGNATURE);
  if (settings.isError || !allowance || !autoLogout || !singleTablet) {
    return (
      <Alert color="red" title="Pengaturan tidak dapat dimuat">
        <Stack gap="sm" align="flex-start">
          <Text>{errorMessage(settings.error)}</Text>
          <Button variant="default" onClick={() => settings.refetch()}>
            Coba lagi
          </Button>
        </Stack>
      </Alert>
    );
  }
  const savingKey = save.isPending ? save.variables?.key : null;
  const activeCount = shifts.data?.filter((s) => modeOf(s, boxIds) === "dilayani").length ?? 0;
  const hasBoxShift = shifts.data?.some((s) => modeOf(s, boxIds) === "box") ?? false;
  const boxWithoutMenu = boxMenu && !boxMenu.value && hasBoxShift;

  return (
    <Stack gap="lg" maw={720}>
      <Title order={2}>Pengaturan</Title>

      <IntSetting setting={allowance} prefix="Rp " min={1} saving={savingKey === ALLOWANCE} onSave={(value) => save.mutate({ key: ALLOWANCE, value })} />

      {signature && (
        <Paper withBorder p="lg">
          <Switch
            size="lg"
            label={signature.label}
            description={signature.description}
            checked={signature.value === true}
            disabled={savingKey === SIGNATURE}
            onChange={(e) => save.mutate({ key: SIGNATURE, value: e.currentTarget.checked })}
          />
          <Text size="sm" c="dimmed" mt="sm">
            Berlaku untuk transaksi berikutnya. Transaksi yang sudah menunggu tanda tangan tidak berubah.
          </Text>
        </Paper>
      )}

      <Paper withBorder p="lg">
        <Switch
          size="lg"
          label={singleTablet.label}
          description={singleTablet.description}
          checked={singleTablet.value === true}
          disabled={savingKey === SINGLE_TABLET}
          onChange={(e) => save.mutate({ key: SINGLE_TABLET, value: e.currentTarget.checked })}
        />
        <Text size="sm" c="dimmed" mt="sm">
          Berlaku dalam beberapa detik. Ubah hanya saat tidak ada antrean.
        </Text>
      </Paper>

      <IntSetting setting={autoLogout} suffix=" menit" min={0} saving={savingKey === AUTO_LOGOUT} onSave={(value) => save.mutate({ key: AUTO_LOGOUT, value })} />

      {boxMenu && <BoxMenuSetting setting={boxMenu} saving={savingKey === BOX_MENU} onSave={(value) => save.mutate({ key: BOX_MENU, value })} />}

      <Paper withBorder p="lg">
        <Stack gap="md">
          <div>
            <Text fw={600}>Shift</Text>
            <Text size="sm" c="dimmed">
              Setiap shift punya satu mode: dilayani kantin (petugas menghitung lauk), box makan otomatis (scan langsung box), atau nonaktif. Semua mode hanya bisa scan pada jam shift-nya.
            </Text>
          </div>
          {!boxShifts && (
            <Alert color="yellow" title="Pengaturan box makan belum tersedia">
              Backend belum memuat setting shift_box_ids, jadi mode "Box makan otomatis" belum bisa disimpan.
            </Alert>
          )}
          {boxWithoutMenu && (
            <Alert color="yellow" title="Menu box makan belum dipilih">
              Ada shift dengan box makan otomatis, tetapi menunya belum dipilih. Scan karyawan shift itu akan ditolak sampai menu dipilih.
            </Alert>
          )}
          {shifts.isLoading ? (
            <Loader size="sm" />
          ) : shifts.isError ? (
            <Text c="red.7">{errorMessage(shifts.error)}</Text>
          ) : (
            shifts.data?.map((s) => (
              <ShiftRow
                key={s.id}
                shift={s}
                mode={modeOf(s, boxIds)}
                onlyActive={activeCount <= 1}
                modeSaving={!boxShifts || changeMode.isPending}
                onChangeMode={(mode) => changeMode.mutate({ shift: s, mode, boxIds })}
              />
            ))
          )}
        </Stack>
      </Paper>
    </Stack>
  );
}