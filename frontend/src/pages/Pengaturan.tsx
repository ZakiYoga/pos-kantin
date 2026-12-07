import "@mantine/dates/styles.css";

import { Alert, Button, Group, Loader, NumberInput, Paper, Stack, Switch, Text, Title } from "@mantine/core";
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

function ShiftRow({ shift }: { shift: Shift }) {
  const queryClient = useQueryClient();
  const [start, setStart] = useState(shift.start_time.slice(0, 5));
  const [end, setEnd] = useState(shift.end_time.slice(0, 5));
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setStart(shift.start_time.slice(0, 5));
    setEnd(shift.end_time.slice(0, 5));
  }, [shift.start_time, shift.end_time]);

  const save = useMutation({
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

  return (
    <Group align="flex-end" wrap="wrap">
      <div style={{ width: 130 }}>
        <Text fw={600}>Shift {shift.name}</Text>
        <Text size="sm" c="dimmed">
          {shift.is_active ? "Dilayani kantin" : "Belum dilayani"}
        </Text>
      </div>
      <TimeInput size="lg" label="Mulai" value={start} onChange={(e) => setStart(e.currentTarget.value)} />
      <TimeInput size="lg" label="Selesai" value={end} onChange={(e) => setEnd(e.currentTarget.value)} error={error} />
      <Button variant="default" disabled={!changed || !start || !end} loading={save.isPending} onClick={() => save.mutate()}>
        Simpan
      </Button>
    </Group>
  );
}

export function Pengaturan() {
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: ["settings"], queryFn: async () => (await api.get<AppSetting[]>("/settings/")).data });
  const shifts = useQuery({ queryKey: ["shifts"], queryFn: async () => (await api.get<Shift[]>("/shifts/")).data });

  const save = useMutation({
    mutationFn: async (v: { key: string; value: number | boolean }) => (await api.patch<AppSetting>(`/settings/${v.key}/`, { value: v.value })).data,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["settings"] });
      queryClient.invalidateQueries({ queryKey: ["kasir", "config"] });
      notifications.show({ color: "green", message: "Pengaturan disimpan." });
    },
    onError: (err) => notifications.show({ color: "red", title: "Gagal menyimpan", message: errorMessage(err) }),
  });

  if (settings.isLoading) return <Loader />;
  const find = (key: string) => settings.data?.find((s) => s.key === key);
  const allowance = find(ALLOWANCE);
  const autoLogout = find(AUTO_LOGOUT);
  const singleTablet = find(SINGLE_TABLET);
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

  return (
    <Stack gap="lg" maw={620}>
      <Title order={2}>Pengaturan</Title>

      <IntSetting setting={allowance} prefix="Rp " min={1} saving={savingKey === ALLOWANCE} onSave={(value) => save.mutate({ key: ALLOWANCE, value })} />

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
          Berlaku saat halaman kasir dibuka ulang.
        </Text>
      </Paper>

      <IntSetting setting={autoLogout} suffix=" menit" min={0} saving={savingKey === AUTO_LOGOUT} onSave={(value) => save.mutate({ key: AUTO_LOGOUT, value })} />

      <Paper withBorder p="lg">
        <Stack gap="md">
          <div>
            <Text fw={600}>Jam operasional shift</Text>
            <Text size="sm" c="dimmed">
              Jam dipakai sebagai informasi dan belum membatasi scan di kasir. Shift yang dilayani kantin ditentukan oleh data shift (saat ini hanya Pagi).
            </Text>
          </div>
          {shifts.isLoading ? <Loader size="sm" /> : shifts.isError ? <Text c="red.7">{errorMessage(shifts.error)}</Text> : shifts.data?.map((s) => <ShiftRow key={s.id} shift={s} />)}
        </Stack>
      </Paper>
    </Stack>
  );
}
