// Downloads on paid passes (API migration 0026): one per device, per title,
// per pass. A download grant on a paid pass carries its claim ("d").
//
// Before serving a claim's file, the gateway asks the API whether the claim
// is still open: not done, and not past its end. Once the file has been
// sent through to the end, the gateway reports the claim done, and the API
// counts that device's download of that title as used. A download that
// fails part-way is never reported, so its place is free again once its
// grant ends.
//
// "Sent through" means this response was delivered in full, and it reached
// the last DONE_SHARE of the file: a download resumed in the middle counts
// when its last part arrives. Anything short of that costs the viewer
// nothing.
//
//   GET  <API_URL>/api/v1/gateway/downloads/<claim>
//   POST <API_URL>/api/v1/gateway/downloads/<claim>/complete
//   X-Velora-Gateway: <expires>.<HMAC-SHA256("veloraug-gateway-download-v1." + claim + "." + expires)>
//
// Only the claim's ID travels: nothing about the viewer. Answers are kept in
// this isolate's memory for FRESH_SECONDS; if the API can't be reached, a
// claim seen open within GRACE_SECONDS carries on.

import type { Fetcher } from "./sessions.ts";

const DOWNLOAD_CONTEXT = "veloraug-gateway-download-v1.";
export const FRESH_SECONDS = 30;
export const GRACE_SECONDS = 120;
// How much of the file a response must reach to count as sent through.
export const DONE_SHARE = 0.95;
const SIGNATURE_SECONDS = 60;
const TIMEOUT_MS = 4000;
const MAX_ENTRIES = 5000;

export type ClaimState = "open" | "closed" | "unknown";

interface Seen {
  open: boolean;
  until: number | null;
  checked: number;
  lastOpen: number | null;
}

const seen = new Map<string, Seen>();
const encoder = new TextEncoder();

function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export async function signDownloadCheck(
  key: CryptoKey,
  claimId: string,
  expires: number,
): Promise<string> {
  const signature = await crypto.subtle.sign(
    "HMAC",
    key,
    encoder.encode(`${DOWNLOAD_CONTEXT}${claimId}.${expires}`),
  );
  return `${expires}.${toBase64Url(new Uint8Array(signature))}`;
}

// For tests: start with nothing remembered.
export function forgetClaims(): void {
  seen.clear();
}

function remember(claimId: string, entry: Seen): void {
  if (seen.size >= MAX_ENTRIES) seen.clear();
  seen.set(claimId, entry);
}

function judge(entry: Seen, now: number): ClaimState {
  if (!entry.open) return "closed";
  if (entry.until !== null && entry.until <= now) return "closed";
  return "open";
}

function base(apiUrl: string): string {
  return apiUrl.replace(/\/+$/, "");
}

export async function claimState(
  key: CryptoKey,
  apiUrl: string,
  claimId: string,
  now: number,
  fetcher: Fetcher,
): Promise<ClaimState> {
  const known = seen.get(claimId);
  if (known !== undefined && now - known.checked < FRESH_SECONDS) {
    return judge(known, now);
  }
  let answer: { open?: unknown; until?: unknown } | null = null;
  try {
    const response = await fetcher(
      `${base(apiUrl)}/api/v1/gateway/downloads/${claimId}`,
      {
        headers: {
          "X-Velora-Gateway": await signDownloadCheck(
            key,
            claimId,
            now + SIGNATURE_SECONDS,
          ),
          Accept: "application/json",
        },
        signal: AbortSignal.timeout(TIMEOUT_MS),
      },
    );
    if (response.status === 200) {
      answer = (await response.json()) as { open?: unknown; until?: unknown };
    }
  } catch {
    answer = null;
  }
  if (answer === null || typeof answer.open !== "boolean") {
    if (known?.lastOpen != null && now - known.lastOpen < GRACE_SECONDS) {
      return judge({ ...known, open: true }, now);
    }
    return "unknown";
  }
  const until =
    typeof answer.until === "number" && Number.isSafeInteger(answer.until)
      ? answer.until
      : null;
  const entry: Seen = {
    open: answer.open,
    until,
    checked: now,
    lastOpen: answer.open ? now : null,
  };
  remember(claimId, entry);
  return judge(entry, now);
}

// Tells the API the claim's file was sent through. Tried twice; the API
// treats a repeat as nothing new. The claim is closed here at once, so this
// grant fetches nothing more.
export async function reportDone(
  key: CryptoKey,
  apiUrl: string,
  claimId: string,
  now: number,
  fetcher: Fetcher,
): Promise<boolean> {
  remember(claimId, { open: false, until: null, checked: now, lastOpen: null });
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const response = await fetcher(
        `${base(apiUrl)}/api/v1/gateway/downloads/${claimId}/complete`,
        {
          method: "POST",
          headers: {
            "X-Velora-Gateway": await signDownloadCheck(
              key,
              claimId,
              now + SIGNATURE_SECONDS,
            ),
            Accept: "application/json",
          },
          signal: AbortSignal.timeout(TIMEOUT_MS),
        },
      );
      if (response.status === 200) return true;
    } catch {
      // Tried again below.
    }
  }
  return false;
}

// Whether a response for bytes [start, end] of a file of `size` bytes reaches
// far enough to count as the file sent through, once delivered in full.
export function reachesTheEnd(end: number, size: number): boolean {
  return size > 0 && end + 1 >= Math.ceil(size * DONE_SHARE);
}

// The body, unchanged, and a promise that is true once every one of its
// `expected` bytes has been passed on: false if the viewer went away first,
// or the body failed.
export function counted(
  body: ReadableStream<Uint8Array>,
  expected: number,
): { body: ReadableStream<Uint8Array>; delivered: Promise<boolean> } {
  let sent = 0;
  let settle: (done: boolean) => void = () => {};
  const delivered = new Promise<boolean>((resolve) => {
    settle = resolve;
  });
  const reader = body.getReader();
  const out = new ReadableStream<Uint8Array>(
    {
      async pull(controller) {
        try {
          const { done, value } = await reader.read();
          if (done) {
            controller.close();
            settle(sent === expected);
            return;
          }
          sent += value.byteLength;
          controller.enqueue(value);
        } catch (error) {
          settle(false);
          controller.error(error);
        }
      },
      cancel(reason) {
        settle(false);
        return reader.cancel(reason);
      },
    },
    // Read from the bucket only as fast as the viewer takes it.
    { highWaterMark: 0 },
  );
  return { body: out, delivered };
}
