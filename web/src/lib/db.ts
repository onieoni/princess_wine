// 폰 안의 저장소 (IndexedDB, Dexie).
// 화면은 이 저장소를 기준으로 그리고, 서버와는 업로드 대기열(outbox)로 맞춘다.
import Dexie, { type Table } from "dexie";
import type { CellarDetail, CellarPatch, Photo, TastingDetail, TastingPatch, Wine, WinePatch } from "../api";

/** 폰에 보관한 기록. 서버 값 위에 아직 못 보낸 수정이 덧씌워져 있다. */
export type LocalTasting = TastingDetail & {
  /** 서버에서 한 번이라도 받은 기록인지 */
  synced: boolean;
  /** 상세 내용까지 받았는지 (목록에서 요약만 받았으면 false) */
  full: boolean;
};

/** 폰에 보관한 셀러 항목 (M11). 기록과 같은 방식. */
export type LocalCellarItem = CellarDetail & {
  synced: boolean;
  full: boolean;
};

/** 아직 서버에 올라가지 않은 사진. 올라간 것이 확인되면 지운다.
 *  기록의 사진(tastingId)이거나 셀러에 넣을 병 사진(cellarItemId)이다. */
export type PendingPhoto = {
  id: string;
  tastingId: string | null;
  cellarItemId?: string | null;
  kind: Photo["kind"];
  blob: Blob;
  createdAt: number;
};

export type OutboxOp =
  | { op: "tasting"; id: string; patch: TastingPatch }
  | { op: "photo"; id: string }
  | { op: "wine-put"; id: string; patch: WinePatch }
  | { op: "wine-patch"; id: string; patch: WinePatch }
  | { op: "delete"; id: string }
  | { op: "structure"; id: string }
  | { op: "retry"; id: string }
  | { op: "cellar-put"; id: string; patch: CellarPatch }
  | { op: "cellar-delete"; id: string };

export type OutboxEntry = OutboxOp & {
  seq?: number;
  /** 관련된 기록 (화면 표시와 기록 삭제 정리에 쓴다) */
  tastingId: string | null;
  /** 관련된 셀러 항목 (M11) */
  cellarItemId?: string | null;
  createdAt: number;
  /** 보낸 횟수 (한 번이라도 보냈으면 서버에 닿았을 수 있다) */
  tries: number;
  /** 다음에 보낼 수 있는 시각 (연결 실패 뒤 기다리는 시간) */
  nextAt: number;
  /** 서버가 거절한 이유. 있으면 다시 보내지 않고 상태 화면에 보여 준다 */
  failed: string | null;
};

export type Meta = { key: string; value: unknown };

export class WineDiaryDB extends Dexie {
  tastings!: Table<LocalTasting, string>;
  wines!: Table<Wine, string>;
  photos!: Table<PendingPhoto, string>;
  outbox!: Table<OutboxEntry, number>;
  meta!: Table<Meta, string>;
  cellar!: Table<LocalCellarItem, string>;

  constructor(name = "wine-diary") {
    super(name);
    this.version(1).stores({
      tastings: "id, status, tasted_at",
      wines: "id",
      photos: "id, tastingId",
      outbox: "++seq, tastingId",
      meta: "key",
    });
    // M11: 셀러 (이미 있는 데이터는 그대로 두고 표·색인만 더한다)
    this.version(2).stores({
      photos: "id, tastingId, cellarItemId",
      outbox: "++seq, tastingId, cellarItemId",
      cellar: "id, updated_at",
    });
  }
}

export const db = new WineDiaryDB();

export async function getMeta<T>(key: string): Promise<T | undefined> {
  return (await db.meta.get(key))?.value as T | undefined;
}

export async function setMeta(key: string, value: unknown): Promise<void> {
  await db.meta.put({ key, value });
}
