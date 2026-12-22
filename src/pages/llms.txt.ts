import type { APIRoute } from "astro";
import { getCollection } from "astro:content";
import { BRIAN_PATH, BRIAN_MOTIVE_PROFILE, COACHING_SINCE, MOTIVE_FOUNDED, YEARS_COACHING, CREDENTIAL_LIST } from "@/lib/author";

// llms.txt (https://llmstxt.org): a plain-Markdown index of the site for AI
// tools. Built from the post collection, so every published post appears here
// automatically, newest first.
export const GET: APIRoute = async ({ site }) => {
  const base = site!.href.replace(/\/$/, "");
  const posts = (await getCollection("post", ({ data }) => data.published)).sort(
    (a, b) => b.data.date.valueOf() - a.data.date.valueOf()
  );

  const line = (title: string, path: string, description: string) =>
    `- [${title}](${base}/${path}): ${description}`;

  const body = [
    "# The Mobility Blog",
    "",
    `> Practical, evidence-informed writing on mobility training, stretching, and joint health, mostly by Brian Murray, a mobility coach who has coached since ${COACHING_SINCE} (${YEARS_COACHING} years), started Motive Training in ${MOTIVE_FOUNDED}, and runs its personal training gym in South Austin, TX. Posts explain why methods work, cite their sources, and say plainly where the evidence is thin.`,
    "",
    "Key ideas the site argues throughout: mobility is the range a joint can reach and control on its own, as distinct from passive flexibility; range needs load, intent, and frequency to last; controlled articular rotations (CARs) assess and maintain range rather than build it; end-range isometrics, PAILs and RAILs, and resistance training are how range becomes usable.",
    "",
    "## Author",
    "",
    `Brian Murray writes most posts and edits the rest. He has coached since ${COACHING_SINCE}, started Motive Training (https://www.movewithpurpose.com) in ${MOTIVE_FOUNDED}, runs its personal training gym in South Austin, TX, and writes for EliteFTS. Guest posts carry their author's own name and credentials in the byline.`,
    "",
    "Credentials:",
    "",
    ...CREDENTIAL_LIST.map((c) => `- ${c}`),
    "",
    `- [Brian Murray, author page](${base}${BRIAN_PATH}): Bio, full credentials, and every post he has written.`,
    `- [Brian Murray at Motive Training](${BRIAN_MOTIVE_PROFILE}): His coach profile at the gym he founded.`,
    "",
    "## Start Here",
    "",
    line("What Is Mobility?", "what-is-mobility", "The site's definition of mobility, how it differs from flexibility, how to test it, and how it's trained. Links to every other topic."),
    "",
    "## Posts",
    "",
    ...posts
      .filter((post) => post.id !== "what-is-mobility")
      .map((post) => line(post.data.title, post.id, post.data.description)),
    "",
    "## About",
    "",
    line("About", "about", "What the site is for, who writes it, and its editorial standards."),
    line("Write With Us", "write-with-us", "How coaches and clinicians can submit guest posts."),
    "",
  ].join("\n");

  return new Response(body, { headers: { "Content-Type": "text/plain; charset=utf-8" } });
};
