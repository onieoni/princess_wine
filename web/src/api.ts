export type Health = {
  status: string;
  version: string;
  time: string;
  data_dir_writable: boolean;
  ffmpeg: boolean;
  web_built: boolean;
};

export type UploadKind = "photo" | "audio";

export type UploadResult = {
  kind: UploadKind;
  received_bytes: number;
  detected_format: string;
  client_content_type: string | null;
  client_filename: string | null;
  duration_sec: number | null;
  saved_as: string;
};

export async function getHealth(): Promise<Health> {
  const res = await fetch("/api/health", { cache: "no-store" });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return (await res.json()) as Health;
}

export async function testUpload(kind: UploadKind, blob: Blob, filename: string): Promise<UploadResult> {
  const form = new FormData();
  form.append("kind", kind);
  form.append("file", blob, filename);
  const res = await fetch("/api/test-upload", { method: "POST", body: form });
  const data: unknown = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail;
    throw new Error(typeof detail === "string" ? detail : `HTTP ${res.status}`);
  }
  return data as UploadResult;
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(2)} MB`;
}

export function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}
