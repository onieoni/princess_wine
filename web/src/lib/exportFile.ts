// 내보내기 (3단계 M15): zip 받기와 폰에 저장하기.
// 아이폰 홈 화면 앱은 내려받기가 잘 안 되므로, 먼저 zip을 받아 두고(1단계)
// 사용자가 '저장하기'를 다시 누르면 공유 시트(파일에 저장)를 연다(2단계). 공유를 못 하면 내려받기 링크로.

/** Content-Disposition 머리글에서 파일 이름 */
export function filenameFromDisposition(header: string | null, fallback = "wine-diary.zip"): string {
  if (!header) return fallback;
  const star = /filename\*=(?:UTF-8'')?([^;]+)/i.exec(header);
  if (star) {
    try {
      return decodeURIComponent(star[1].trim().replace(/^"|"$/g, ""));
    } catch {
      /* 아래에서 */
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain ? plain[1].trim() : fallback;
}

export function formatMb(bytes: number): string {
  const mb = bytes / 1024 / 1024;
  if (mb < 0.1) return "0.1MB 미만";
  return `${mb < 10 ? mb.toFixed(1) : Math.round(mb)}MB`;
}

/** zip을 받아 파일로. 받는 동안 받은 바이트 수를 알려 준다. */
export async function downloadZip(url: string, onProgress?: (received: number, total: number | null) => void): Promise<File> {
  let res: Response;
  try {
    res = await fetch(url, { cache: "no-store" });
  } catch {
    throw new Error("맥미니에 연결할 수 없어요. Tailscale이 켜져 있는지 확인해 주세요.");
  }
  if (!res.ok) throw new Error(`내보내기를 만들지 못했어요 (HTTP ${res.status})`);
  const total = Number(res.headers.get("content-length")) || null;
  const name = filenameFromDisposition(res.headers.get("content-disposition"));
  if (!res.body) return new File([await res.blob()], name, { type: "application/zip" });

  const reader = res.body.getReader();
  const chunks: Uint8Array<ArrayBuffer>[] = [];
  let received = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
    received += value.length;
    onProgress?.(received, total);
  }
  return new File(chunks, name, { type: "application/zip" });
}

/** 공유 시트로 파일을 넘길 수 있는지 (아이폰: '파일에 저장') */
export function canShareFile(file: File): boolean {
  try {
    return typeof navigator.share === "function" && !!navigator.canShare?.({ files: [file] });
  } catch {
    return false;
  }
}
