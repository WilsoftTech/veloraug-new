// 0026: a paid pass's download grant carries a claim. The gateway serves it
// while the API says the claim is open, and reports it done once the file
// has been sent through to the end.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { beforeEach, test } from "node:test";

import {
  DONE_SHARE,
  forgetClaims,
  reachesTheEnd,
  signDownloadCheck,
} from "../src/downloads.ts";
import { importSigningKey, verifyGrant } from "../src/grant.ts";
import { type Env, handle } from "../src/index.ts";
import { signCheck } from "../src/sessions.ts";
import { FakeBucket, signGrant } from "./support.ts";

const SECRET = "a-test-signing-key-that-is-long-enough-000";
const MOVIE = "2f0c1d6e-8a4b-4c3d-9e5f-0a1b2c3d4e5f";
const ORIGINAL = "7d9e8f10-1a2b-4c3d-8e4f-5a6b7c8d9e0f";
const CLAIM = "5b1c2d3e-4f5a-4b6c-8d7e-9f0a1b2c3d4e";
const NOW = 1_800_000_000;
const API = "https://api.example";
const PREFIX = `movies/${MOVIE}/${ORIGINAL}`;
const FILE = "720p/download.mp4";
// 100 bytes: the last 5 are past DONE_SHARE.
const VIDEO = "0123456789".repeat(10);

interface Call {
  url: string;
  method: string;
  header: string | null;
}

let bucket: FakeBucket;
let env: Env;
let calls: Call[];
let open: boolean;
let later: Promise<unknown>[];

function fetcher(input: string, init?: RequestInit): Promise<Response> {
  const headers = new Headers(init?.headers);
  calls.push({
    url: input,
    method: init?.method ?? "GET",
    header: headers.get("X-Velora-Gateway"),
  });
  if (input.endsWith("/complete")) {
    open = false;
    return Promise.resolve(Response.json({ completed: true }));
  }
  return Promise.resolve(Response.json({ open, until: open ? NOW + 3600 : null }));
}

beforeEach(() => {
  forgetClaims();
  bucket = new FakeBucket();
  bucket.put(`${PREFIX}/${FILE}`, VIDEO, "video/mp4");
  env = {
    MEDIA: bucket,
    PLAYBACK_SIGNING_KEY: SECRET,
    ALLOWED_ORIGINS: "http://localhost:8765",
    API_URL: API,
  };
  calls = [];
  open = true;
  later = [];
});

function claimedGrant(claim: string | null = CLAIM) {
  return signGrant(SECRET, {
    m: MOVIE,
    o: ORIGINAL,
    e: NOW + 3600,
    p: "download",
    ...(claim ? { d: claim } : {}),
  });
}

async function fetchFile(
  grant: string,
  { range, now = NOW, read = true }: { range?: string; now?: number; read?: boolean } = {},
) {
  const headers = range ? { Range: range } : undefined;
  const response = await handle(
    new Request(`https://media.example/v1/${grant}/${FILE}`, { headers }),
    env,
    now,
    fetcher,
    (work) => later.push(work),
  );
  if (!read) return { response, text: null };
  const text = response.body ? await response.text() : null;
  await Promise.all(later);
  return { response, text };
}

const reported = () => calls.filter((c) => c.method === "POST");

test("a claimed download is served and reported done once sent through", async () => {
  const grant = await claimedGrant();
  const { response, text } = await fetchFile(grant);

  assert.equal(response.status, 200);
  assert.equal(text, VIDEO);
  assert.equal(calls[0].url, `${API}/api/v1/gateway/downloads/${CLAIM}`);
  assert.equal(reported().length, 1);
  assert.equal(reported()[0].url, `${API}/api/v1/gateway/downloads/${CLAIM}/complete`);
  const key = await importSigningKey(SECRET);
  assert.equal(reported()[0].header, await signDownloadCheck(key, CLAIM, NOW + 60));

  // Done: the same grant fetches nothing more.
  const again = await fetchFile(grant, { range: "bytes=0-9" });
  assert.equal(again.response.status, 403);
});

test("a download abandoned part-way is never reported", async () => {
  const grant = await claimedGrant();
  const { response } = await fetchFile(grant, { read: false });
  await response.body?.cancel();
  await Promise.all(later);

  assert.equal(reported().length, 0);
});

test("only the part reaching the end counts, when resumed", async () => {
  const grant = await claimedGrant();
  const first = await fetchFile(grant, { range: "bytes=0-49" });
  assert.equal(first.response.status, 206);
  assert.equal(reported().length, 0, "the first half isn't the end");

  const rest = await fetchFile(grant, { range: "bytes=50-" });
  assert.equal(rest.response.status, 206);
  assert.equal(rest.text, VIDEO.slice(50));
  assert.equal(reported().length, 1);
});

test("a closed claim is refused, and an unreachable API means try later", async () => {
  open = false;
  const closed = await fetchFile(await claimedGrant());
  assert.equal(closed.response.status, 403);
  assert.deepEqual(bucket.requested, []);

  forgetClaims();
  env.API_URL = undefined;
  const unset = await fetchFile(await claimedGrant());
  assert.equal(unset.response.status, 503);
});

test("a download without a claim is served as before, and never reported", async () => {
  const { response } = await fetchFile(await claimedGrant(null));
  assert.equal(response.status, 200);
  assert.equal(calls.length, 0);
});

test("a claim is only for a download, and must be an ID", async () => {
  const key = await importSigningKey(SECRET);
  for (const claims of [
    { m: MOVIE, o: ORIGINAL, e: NOW + 60, p: "playback", d: CLAIM },
    { m: MOVIE, o: ORIGINAL, e: NOW + 60, p: "download", d: "not-an-id" },
  ]) {
    assert.equal(await verifyGrant(key, await signGrant(SECRET, claims), NOW), null);
  }
});

test("how far counts as the end", () => {
  assert.equal(DONE_SHARE, 0.95);
  assert.equal(reachesTheEnd(99, 100), true);
  assert.equal(reachesTheEnd(94, 100), true);
  assert.equal(reachesTheEnd(93, 100), false);
  assert.equal(reachesTheEnd(-1, 0), false);
});

test("the grant and checks match the API's, from the shared vector", async () => {
  const vector = JSON.parse(
    readFileSync(new URL("./download-vector.json", import.meta.url), "utf8"),
  );
  const key = await importSigningKey(vector.key);
  assert.equal(
    await signDownloadCheck(key, vector.claim_id, vector.check_expires),
    vector.check,
  );
  // Its own context: a session's question is never a claim's.
  assert.equal(
    await signCheck(key, vector.claim_id, vector.check_expires),
    vector.session_style_check,
  );
  assert.notEqual(vector.check, vector.session_style_check);
  assert.deepEqual(await verifyGrant(key, vector.grant, vector.expires - 1), {
    movieId: vector.movie_id,
    originalId: vector.original_id,
    expires: vector.expires,
    purpose: "download",
    claimId: vector.claim_id,
  });
});
