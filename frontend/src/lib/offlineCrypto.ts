"use client";

import nacl from "tweetnacl";

const DB_NAME = "ghost_paper_offline_db";
const DB_VERSION = 1;
const STORES = ["centre_config", "encrypted_bundles", "unlock_receipts", "submission_queue"] as const;
type StoreName = (typeof STORES)[number];

export interface StoredCentreBundle {
  key: string;
  bundle_id: string;
  centre_id: number;
  centre_code: string;
  connectivity_mode: string;
  paper_id: string;
  numeric_exam_id: number;
  bundle_hash: string;
  encrypted_bundle_b64: string;
  centre_key_b64: string;
  authority_ed25519_pubkey_b64: string;
  scheduled_start: string;
  scheduled_end: string;
  synced_at: string;
}

export interface QueuedSubmission {
  id: string;
  centre_id: number;
  paper_id: string;
  candidate_hash: string;
  answers: Record<number, number>;
  submitted_at: string;
  synced: boolean;
}

export interface DecryptedExamQuestion {
  position: number;
  topic_id: number;
  stem: string;
  options: string[];
}

export interface DecryptedExamBundle {
  paper_id: string;
  centre_id: number;
  questions: DecryptedExamQuestion[];
}

function openOfflineDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      for (const name of STORES) {
        if (!db.objectStoreNames.contains(name)) {
          db.createObjectStore(name, { keyPath: "key" });
        }
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function idbPut<T extends { key: string }>(store: StoreName, value: T): Promise<void> {
  const db = await openOfflineDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(store, "readwrite");
    tx.objectStore(store).put(value);
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
  });
}

export async function idbGetAll<T>(store: StoreName): Promise<T[]> {
  const db = await openOfflineDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(store, "readonly");
    const req = tx.objectStore(store).getAll();
    req.onsuccess = () => resolve((req.result || []) as T[]);
    req.onerror = () => reject(req.error);
  });
}

export function b64ToBytes(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    out[i] = bin.charCodeAt(i);
  }
  return out;
}

export function bytesToB64(bytes: Uint8Array): string {
  let bin = "";
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin);
}

export async function sha256HexBrowser(input: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(input));
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

async function deriveCentreMask(
  centreKeyBytes: Uint8Array,
  nonce: Uint8Array,
  examId: number,
  centreId: number
): Promise<Uint8Array> {
  const info = new Uint8Array(6);
  const dv = new DataView(info.buffer);
  dv.setUint32(0, examId, false);
  dv.setUint16(4, centreId, false);

  const keyMaterial = await crypto.subtle.importKey(
    "raw",
    centreKeyBytes as unknown as BufferSource,
    "HKDF",
    false,
    ["deriveBits"]
  );
  const bits = await crypto.subtle.deriveBits(
    {
      name: "HKDF",
      hash: "SHA-256",
      salt: nonce as unknown as BufferSource,
      info: info as unknown as BufferSource,
    },
    keyMaterial,
    256
  );
  return new Uint8Array(bits);
}

export async function decryptBundleWithPaperKey(
  paperKeyB64: string,
  encryptedBundleB64: string
): Promise<DecryptedExamBundle> {
  const paperKey = b64ToBytes(paperKeyB64);
  const blob = b64ToBytes(encryptedBundleB64);
  const nonce = blob.slice(0, 12);
  const ciphertext = blob.slice(12);

  const aesKey = await crypto.subtle.importKey(
    "raw",
    paperKey as unknown as BufferSource,
    "AES-GCM",
    false,
    ["decrypt"]
  );
  const plainBuf = await crypto.subtle.decrypt(
    { name: "AES-GCM", iv: nonce as unknown as BufferSource },
    aesKey,
    ciphertext as unknown as BufferSource
  );
  const text = new TextDecoder().decode(plainBuf);
  return JSON.parse(text) as DecryptedExamBundle;
}

export async function verifyAndDecryptOfflineBundle(
  tokenStr: string,
  stored: StoredCentreBundle
): Promise<DecryptedExamBundle> {
  const trimmed = tokenStr.trim();
  if (!trimmed.startsWith("GP1:")) {
    throw new Error("Invalid token format (must start with GP1:)");
  }
  const tokenBytes = new TextEncoder().encode(trimmed);
  if (tokenBytes.length > 200) {
    throw new Error(`Token length (${tokenBytes.length} bytes) exceeds 200-byte maximum.`);
  }

  const raw = b64ToBytes(trimmed.slice(4));
  if (raw.length !== 119) {
    throw new Error(`Malformed token binary length (${raw.length} bytes, expected 119 bytes).`);
  }

  const body = raw.slice(0, 55);
  const sig = raw.slice(55, 119);
  const pubkey = b64ToBytes(stored.authority_ed25519_pubkey_b64);
  if (!nacl.sign.detached.verify(body, sig, pubkey)) {
    throw new Error("Ed25519 signature verification FAILED — token is forged or corrupted.");
  }

  const dv = new DataView(body.buffer, body.byteOffset, body.byteLength);
  const version = dv.getUint8(0);
  const examId = dv.getUint32(1, false);
  const centreId = dv.getUint16(5, false);
  const notBefore = dv.getUint32(7, false);
  const expiresAt = dv.getUint32(11, false);
  const nonce = body.slice(15, 23);
  const wrappedKey = body.slice(23, 55);

  if (version !== 1) throw new Error("Unsupported offline token version.");
  if (centreId !== 0 && centreId !== stored.centre_id) {
    throw new Error(`Token is bound to Centre #${centreId}, not Centre #${stored.centre_id}.`);
  }
  if (examId !== stored.numeric_exam_id) {
    throw new Error("Token exam ID does not match the pre-synced bundle.");
  }

  const nowSec = Math.floor(Date.now() / 1000);
  if (nowSec < notBefore || nowSec > expiresAt) {
    throw new Error("Offline token is outside the authorized exam time window.");
  }

  const centreKey = b64ToBytes(stored.centre_key_b64);
  const mask = await deriveCentreMask(centreKey, nonce, examId, centreId);
  const paperKey = new Uint8Array(32);
  for (let i = 0; i < 32; i++) {
    paperKey[i] = wrappedKey[i] ^ mask[i];
  }

  return decryptBundleWithPaperKey(bytesToB64(paperKey), stored.encrypted_bundle_b64);
}
