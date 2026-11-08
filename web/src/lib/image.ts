// 사진을 올리기 전에 폰에서 줄인다 (긴 변 2,048px JPEG). 아이폰 원본 약 2MB → 300KB 안팎.
// 줄이지 못하면(디코딩 실패·너무 오래 걸림) 원본을 그대로 보내고, 서버가 처리한다.

const DECODE_TIMEOUT_MS = 10_000;

export async function shrinkImage(file: Blob, maxSide = 2048, quality = 0.85): Promise<Blob> {
  const url = URL.createObjectURL(file);
  try {
    const img = new Image();
    img.src = url;
    // 최신 브라우저는 EXIF 방향을 반영한 크기로 읽는다. 디코딩이 멈추면(화면이 가려진 경우 등) 원본으로
    await Promise.race([
      img.decode(),
      new Promise((_, reject) => setTimeout(() => reject(new Error("decode timeout")), DECODE_TIMEOUT_MS)),
    ]);
    const longest = Math.max(img.naturalWidth, img.naturalHeight);
    if (!longest) return file;
    const scale = Math.min(1, maxSide / longest);
    if (scale === 1 && file.type === "image/jpeg") return file;

    const canvas = document.createElement("canvas");
    canvas.width = Math.round(img.naturalWidth * scale);
    canvas.height = Math.round(img.naturalHeight * scale);
    const ctx = canvas.getContext("2d");
    if (!ctx) return file;
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", quality));
    return blob ?? file;
  } catch {
    return file;
  } finally {
    URL.revokeObjectURL(url);
  }
}
