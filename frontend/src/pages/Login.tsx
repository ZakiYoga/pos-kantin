import { Alert, Button, Center, Paper, PasswordInput, Stack, TextInput, Title, Text } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { errorMessage } from "../lib/api";
import { useAuth } from "../lib/auth";
import { homePath } from "../lib/types";

export function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (user) return <Navigate to={homePath(user.role)} replace />;

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const me = await login(username.trim(), password);
      navigate(homePath(me.role), { replace: true });
    } catch (err) {
      setError(errorMessage(err, "Gagal masuk. Coba lagi."));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Center mih="100vh" p="md" bg="gray.0">
      <Paper withBorder p="xl" w={400} maw="100%">
        <form onSubmit={onSubmit}>
          <Stack gap="md">
            <div>
              <Title order={2}>Masuk</Title>
              <Text c="dimmed">POS Kantin Karyawan</Text>
            </div>
            {error && (
              <Alert color="red" variant="light">
                {error}
              </Alert>
            )}
            <TextInput
              label="Username"
              value={username}
              onChange={(e) => setUsername(e.currentTarget.value)}
              autoComplete="username"
              autoFocus
              required
            />
            <PasswordInput
              label="Kata sandi"
              value={password}
              onChange={(e) => setPassword(e.currentTarget.value)}
              autoComplete="current-password"
              required
            />
            <Button type="submit" loading={submitting} fullWidth>
              Masuk
            </Button>
          </Stack>
        </form>
      </Paper>
    </Center>
  );
}
