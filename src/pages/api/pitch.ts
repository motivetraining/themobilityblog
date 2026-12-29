import type { APIRoute } from "astro";

// Receives the form on /write-with-us (src/components/PitchForm.astro), checks
// it, and forwards it to a private Zapier webhook that puts it in Brian's inbox
// with the "Blog Pitches" label. The webhook address lives in the PITCH_WEBHOOK_URL
// environment variable on Vercel: anyone who has it can skip these checks, so
// keep it out of the repo and out of anything sent to the browser.
export const prerender = false;

const MIN_SECONDS = 4;

type Field = { label: string; min?: number; max: number; multiline?: boolean };

const CONTACT: Record<string, Field> = {
  name: { label: "Your name", min: 2, max: 100 },
  email: { label: "Email", max: 200 },
};
const PITCH: Record<string, Field> = {
  credentials: { label: "Credentials", min: 2, max: 300 },
  clients: { label: "Who you coach or treat", min: 10, max: 500 },
  work: { label: "Link to your work", max: 500 },
  topic: { label: "Proposed topic", min: 5, max: 150 },
  outline: { label: "Outline", min: 200, max: 6000, multiline: true },
  links: { label: "Companies or sites you'd want linked", min: 2, max: 500 },
};
const MESSAGE: Record<string, Field> = {
  message: { label: "Message", min: 10, max: 6000, multiline: true },
};

const reply = (status: number, error?: string) =>
  new Response(JSON.stringify(error ? { error } : { ok: true }), {
    status,
    headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
  });

const isWebUrl = (value: string) => {
  try {
    return /^https?:$/.test(new URL(value).protocol);
  } catch {
    return false;
  }
};

export const POST: APIRoute = async ({ request }) => {
  // The form posts JSON from a script; bots that post the bare form stop here.
  if (!request.headers.get("content-type")?.startsWith("application/json")) {
    return reply(415, "Please send this from the form on the site.");
  }

  let data: Record<string, unknown>;
  try {
    const raw = await request.text();
    if (raw.length > 30_000) return reply(413, "That's too long to send.");
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("not an object");
    data = parsed;
  } catch {
    return reply(400, "Something went wrong reading the form. Please try again.");
  }

  // `fax` is hidden from people, and nobody fills this in within seconds.
  // These say so rather than faking success, in case a real person trips one.
  if (data.fax || typeof data.seconds !== "number" || data.seconds < MIN_SECONDS) {
    return reply(400, "That looked automated. Wait a few seconds and send it again.");
  }

  const isPitch = data.kind !== "message";
  const fields = { ...CONTACT, ...(isPitch ? PITCH : MESSAGE) };
  const values: Record<string, string> = {};
  for (const [key, field] of Object.entries(fields)) {
    let value = typeof data[key] === "string" ? (data[key] as string).trim() : "";
    if (!field.multiline) value = value.replace(/\s+/g, " ");
    if (!value) return reply(400, `${field.label} is missing.`);
    if (field.min && value.length < field.min) {
      return reply(400, `${field.label} needs at least ${field.min} characters.`);
    }
    if (value.length > field.max) return reply(400, `${field.label} is over the ${field.max}-character limit.`);
    values[key] = value;
  }
  if (!/^[^\s@<>",;:()]+@[^\s@<>",;:()]+\.[^\s@<>",;:()]+$/.test(values.email)) {
    return reply(400, "That email address doesn't look right.");
  }
  if (isPitch && !isWebUrl(values.work)) {
    return reply(400, "Link to your work should be a full address starting with https://");
  }
  if (isPitch && data.agree !== true) return reply(400, "Please confirm the guest post rules.");

  const webhook = process.env.PITCH_WEBHOOK_URL;
  const unavailable = "We couldn't send that just now. Please try again later.";
  if (!webhook) {
    console.error("PITCH_WEBHOOK_URL is not set");
    return reply(503, unavailable);
  }

  const text = Object.entries(fields)
    .map(([key, field]) => `${field.label}:${field.multiline ? "\n" : " "}${values[key]}`)
    .join("\n\n");
  try {
    const response = await fetch(webhook, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: values.name,
        email: values.email,
        subject: isPitch ? `Pitch: ${values.topic}` : `Blog message from ${values.name}`,
        text: `${text}\n\n--\nSent from the form at themobilityblog.com/write-with-us`,
      }),
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) throw new Error(`Webhook returned ${response.status}`);
  } catch (error) {
    // Log the reason only: the error must not carry the webhook address.
    console.error("Pitch not forwarded:", error instanceof Error ? error.name : "unknown error");
    return reply(502, unavailable);
  }
  return reply(200);
};
