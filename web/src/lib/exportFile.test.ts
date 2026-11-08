import { describe, expect, it } from "vitest";
import { filenameFromDisposition, formatMb } from "./exportFile";

describe("내보내기 파일", () => {
  it("Content-Disposition에서 파일 이름", () => {
    expect(filenameFromDisposition('attachment; filename="wine-diary-20261108-photos.zip"')).toBe("wine-diary-20261108-photos.zip");
    expect(filenameFromDisposition("attachment; filename*=UTF-8''%EC%99%80%EC%9D%B8.zip")).toBe("와인.zip");
    expect(filenameFromDisposition(null)).toBe("wine-diary.zip");
    expect(filenameFromDisposition("attachment")).toBe("wine-diary.zip");
  });

  it("크기 표시", () => {
    expect(formatMb(1000)).toBe("0.1MB 미만");
    expect(formatMb(1.5 * 1024 * 1024)).toBe("1.5MB");
    expect(formatMb(52.4 * 1024 * 1024)).toBe("52MB");
  });
});
