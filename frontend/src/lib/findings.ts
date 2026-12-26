// Damaged places of a drive. They wait in the database of the browser (IndexedDB) until they are sent,
// so a road without a mobile network or a closed tab does not delete them.
import { api, ApiError } from "./api";
import { metres, type Place } from "./track";

export type Finding = Place & {
  id: string;
  user_id: string; // another person can use the same device
  score: number;
  potholes: number;
  photo: Blob;
  taken_at: string;
};

const SAME_PLACE = 15; // metres, the car needs some pictures to pass one hole

function openDatabase() {
  return new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open("roadscan", 1);
    request.onupgradeneeded = () =>
      request.result.createObjectStore("findings", { keyPath: "id" });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

async function inStore<T>(
  mode: IDBTransactionMode,
  action: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const database = await openDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const store = database
        .transaction("findings", mode)
        .objectStore("findings");
      const request = action(store);
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error);
    });
  } finally {
    database.close();
  }
}

export const keepFinding = (finding: Finding) =>
  inStore("readwrite", (store) => store.put(finding));
export const forgetFinding = (id: string) =>
  inStore("readwrite", (store) => store.delete(id));

export async function waitingFindings(userId: string): Promise<Finding[]> {
  const all = await inStore<Finding[]>("readonly", (store) => store.getAll());
  return all
    .filter((finding) => finding.user_id === userId)
    .sort((a, b) => a.taken_at.localeCompare(b.taken_at));
}

/** One finding for each place: the worst picture stays. Returns the new list and the one that has to go. */
export function addFinding(list: Finding[], next: Finding) {
  const near = list.find((finding) => metres(finding, next) < SAME_PLACE);
  if (!near) return { list: [...list, next], replaced: null };
  if (near.score >= next.score) return { list, replaced: next };
  return {
    list: list.map((finding) => (finding === near ? next : finding)),
    replaced: near,
  };
}

/** The server looks at the photo again with its own copy of the network. */
export async function sendFinding(finding: Finding) {
  const form = new FormData();
  form.append("file", finding.photo, "road.jpg");
  form.append("latitude", String(finding.latitude));
  form.append("longitude", String(finding.longitude));
  form.append("taken_at", finding.taken_at);
  try {
    await api.post("/scans", form);
  } catch (error) {
    // A photo that the server does not accept will never work. For everything else we try again later.
    if (!(error instanceof ApiError) || ![400, 422].includes(error.status))
      throw error;
  }
  await forgetFinding(finding.id);
}
