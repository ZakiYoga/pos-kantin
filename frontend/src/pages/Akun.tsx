import { Alert, Button, Group, Paper, PasswordInput, Stack, Text, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api, errorMessage } from "../lib/api";
import { fieldErrors } from "../lib/apiHelpers";
import { useAuth } from "../lib/auth";
import { ROLE_LABEL } from "../lib/types";

const empty = { old_password: "", new_password: "", confirm: "" };

export function Akun() {
    const { user } = useAuth();
    const [values, setValues] = useState(empty);
    const [errors, setErrors] = useState<Record<string, string>>({});
    const [general, setGeneral] = useState<string | null>(null);

    const save = useMutation({
        mutationFn: () => api.post("/auth/me/password/", { old_password: values.old_password, new_password: values.new_password }),
        onSuccess: () => {
            setValues(empty);
            setErrors({});
            setGeneral(null);
            notifications.show({ color: "green", message: "Kata sandi berhasil diubah." });
        },
        onError: (err) => {
            const fe = fieldErrors(err);
            setErrors(fe);
            setGeneral(Object.keys(fe).length ? null : errorMessage(err));
        },
    });

    const submit = () => {
        const required: Record<string, string> = {};
        if (!values.old_password) required.old_password = "Kata sandi lama wajib diisi.";
        if (!values.new_password) required.new_password = "Kata sandi baru wajib diisi.";
        else if (values.new_password === values.old_password) required.new_password = "Kata sandi baru harus berbeda dari yang lama.";
        if (values.new_password && values.confirm !== values.new_password) required.confirm = "Konfirmasi tidak sama dengan kata sandi baru.";
        setErrors(required);
        setGeneral(null);
        if (Object.keys(required).length === 0) save.mutate();
    };

    const set = (key: keyof typeof empty) => (value: string) => setValues((v) => ({ ...v, [key]: value }));

    if (!user) return null;

    return (
        <Stack gap="lg" maw={720}>
            <Title order={2}>Akun saya</Title>

            <Paper withBorder p="lg">
                <Text fw={700} fz={26} lh={1.2}>
                    {user.full_name}
                </Text>
                <Text c="dimmed">
                    {user.username} · {ROLE_LABEL[user.role]}
                </Text>
            </Paper>

            <Paper withBorder p="lg">
                <Stack gap="md">
                    <div>
                        <Text fw={600}>Ubah kata sandi</Text>
                        <Text size="sm" c="dimmed">
                            Masukkan kata sandi lama, lalu kata sandi baru yang sulit ditebak.
                        </Text>
                    </div>
                    {general && (
                        <Alert color="red" variant="light">
                            {general}
                        </Alert>
                    )}
                    <PasswordInput
                        size="lg"
                        label="Kata sandi lama"
                        autoComplete="current-password"
                        value={values.old_password}
                        onChange={(e) => set("old_password")(e.currentTarget.value)}
                        error={errors.old_password}
                    />
                    <PasswordInput
                        size="lg"
                        label="Kata sandi baru"
                        autoComplete="new-password"
                        value={values.new_password}
                        onChange={(e) => set("new_password")(e.currentTarget.value)}
                        error={errors.new_password}
                    />
                    <PasswordInput
                        size="lg"
                        label="Ulangi kata sandi baru"
                        autoComplete="new-password"
                        value={values.confirm}
                        onChange={(e) => set("confirm")(e.currentTarget.value)}
                        error={errors.confirm}
                        onKeyDown={(e) => e.key === "Enter" && submit()}
                    />
                    <Group justify="flex-end">
                        <Button onClick={submit} loading={save.isPending}>
                            Simpan kata sandi
                        </Button>
                    </Group>
                </Stack>
            </Paper>
        </Stack>
    );
}