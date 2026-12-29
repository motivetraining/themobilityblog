# The Mobility Blog

Astro static site, rebuilt off WordPress. Deployed on Vercel at
[vercel.com/motive-a09ec8ec/themobilityblog](https://vercel.com/motive-a09ec8ec/themobilityblog).

## Commands

```bash
npm ci           # install exactly what package-lock.json pins
npm run dev      # local dev
npm run build    # astro check + astro build
npm run preview  # preview built output
```

Every library version is pinned in `package-lock.json`. Vercel installs from
it with `npm ci` (`installCommand` in `vercel.json`), and so does the Drive
publisher before it builds, so a deploy can't pick up a newer library than
the one that was tested. To update a library, run `npm update <name>`, build,
and commit the changed lockfile with it. Don't add a second lockfile
(`bun.lock` is gitignored for that reason).

## Adding a post

Create `src/content/post/{slug}.md`:

```yaml
---
title: "Post Title"
description: "Meta description, ~155 chars"
date: "2026-01-01T00:00:00Z"
dateModified: "2026-02-01T00:00:00Z"   # only when revising
featuredImage: "/images/posts/your-image.jpg"
imageAlt: "Describe what the image shows"   # optional; falls back to the title
author: "Guest Name, Credentials"          # optional; defaults to Brian Murray
authorUrl: "https://guest-site.com/"       # optional
categories:
  - "Mobility"
tags:                                       # 1 to 3 topic slugs from src/lib/topics.ts
  - "hips"
  - "assessment"
published: true
---

Body in Markdown.
```

The file name (`{slug}`) becomes the URL: `src/content/post/what-is-mobility.md` → `/what-is-mobility`.

### Tags and Topic Pages

`tags` drive the topic pages (`/topics` and `/topics/{slug}`), the topic links
on each post and post card, and the "Keep Reading" picks (posts sharing the
most tags come first). Tags are slugs from the list in `src/lib/topics.ts`;
anything not on that list fails the build, so a typo can't create a stray
topic. To add a topic, add it there with a label and one-line description, and
add the slug to `KNOWN_TAGS` in `.github/scripts/publish_from_drive.py`. A
topic page with only one post is published but marked `noindex` until a
second post joins it.

Each topic page can have an intro: a Markdown file at
`src/content/topic/{slug}.md` (body only, no frontmatter) that renders above
the post list in place of the one-line description. `briefs/topic-intros.md`
is the brief for writing them. A file named for a topic that isn't in
`src/lib/topics.ts` fails the build.

`categories` is left over from WordPress (nearly every post is "Mobility") and
now only feeds the `articleSection` in the post's structured data.

### Search

`/search` runs on [Pagefind](https://pagefind.app): a static index built after
`astro build` (the `searchIndex()` integration in `astro.config.mjs`) and
served from `/pagefind`. Only post bodies are indexed (the `<article>` with
`data-pagefind-body`), and results can be filtered by topic. There's nothing to
run by hand; the index is rebuilt on every deploy. It doesn't exist under
`npm run dev`, so check search with `npm run build && npm run preview`.

### Pitch Form

The form on `/write-with-us` is `src/components/PitchForm.astro`. It posts to
`src/pages/api/pitch.ts` (the site's one server function), which checks the
submission and forwards it to a private Zapier workflow that files it in Gmail
under the "Blog Pitches" label, outside the inbox.

The workflow's webhook address is the `PITCH_WEBHOOK_URL` environment variable
on Vercel (Production and Preview). It's read when the page is built and again
when the form is sent, so redeploy after changing it. Without it the page says
the form is closed. Don't commit the address: anyone who has it can skip the
checks.

### Links Between Posts

Link to other posts with relative paths (`[What Is Mobility?](/what-is-mobility)`),
not `https://themobilityblog.com/...` URLs, which bounce through two redirects
(apex → www, trailing slash stripped) before landing.

Keep featured images at or under 1600px wide. The Drive publisher shrinks
queued images to that automatically; images added by hand should be resized
before committing. On the live site, featured images are served through
Vercel's image optimizer (configured in `astro.config.mjs`), which converts
them to AVIF/WebP at the width each layout needs, so the 1600px JPG is only
the source.

Images inside a post body (`![alt text](/images/posts/file.jpg)`) get their
width, height, and lazy loading added at build time (`src/lib/rehype-content.mjs`),
so the text doesn't jump as they load. Always write the alt text: it's what
screen readers and image search read. Tables in a post are wrapped so they
scroll sideways on a phone.

### Links to Motive Training

Every link to movewithpurpose.com gets UTM parameters at build time
(`src/lib/utm.mjs`), so Motive's Google Analytics can attribute visits and
sign-ups to the blog: `utm_source=themobilityblog`, `utm_campaign=blog`,
`utm_medium` = `nav`, `footer`, `post`, or `page`, and `utm_content` = the post
slug (or the nav item). Write links in posts as plain URLs; the tags are added
automatically, and a link that already has `utm_source` is left alone. The
header's KINSTRETCH Online link points at
`movewithpurpose.com/kinstretch-online`, the program's sales page.

### Analytics

Google Analytics (GA4, the blog's own property) is loaded by
`src/components/Analytics.astro`. It reports only from the live site, not from
local dev or Vercel preview deployments. A click on any movewithpurpose.com
link sends a `kso_click` event (KINSTRETCH Online links) or `motive_click`
event (everything else), with `placement` and `link_content` taken from the
link's UTM tags. To report on those two fields in GA, register them as
event-scoped custom dimensions (Admin → Custom definitions).

### Search Console Audit

`npm run audit:gsc` (add `-- --json` for everything) prints what people
searched to find the blog over the last 28 and 90 days, which pages they
landed on, and the prior 28 days for comparison. The monthly topic-plan
routine reads it. It needs `GSC_SERVICE_ACCOUNT_KEY` in the environment, and
that service account must be a user on the `themobilityblog.com` Search
Console property (Settings → Users and permissions).

### Sitemap

`/sitemap-index.xml` is generated from the built pages. Pages marked
`noindex` (search, 404, one-post topic pages) are left out automatically, and
each post's `lastmod` comes from its `dateModified` (or `date`). Set
`dateModified` when you substantially revise a post so search engines
recrawl it.

### Heading case

`title` (H1) and every `##`/`###` heading in the body are Title Case, no
exceptions — this is the convention across every existing post. Capitalize
every word except articles, coordinating conjunctions, and prepositions of
three letters or fewer (a, an, the, and, but, or, of, in, on, to, up), and
always capitalize the first and last word of the heading regardless of
length — a 4+ letter word like "from," "with," or "into" is capitalized
even mid-heading. Example: "Where the Restriction Actually Comes From,"
not "Where the restriction actually comes from."

## Design

- **Font:** Sora, served from this site (`@fontsource-variable/sora`) and
  preloaded in `src/layouts/BaseLayout.astro`. There is no request to Google
  Fonts.
- **Shared styles** live in `src/styles/global.css`: the tinted header band
  (`.hero-band`), the gradient text (`.text-brand-gradient`), card hover
  (`.card-image`), long-form copy (`.prose` overrides), and the reading
  progress bar on posts.
- **Post pages** show a reading time, a progress bar, and an "In This Post"
  list built from the post's `##` headings (posts with three or more).
- **Header:** a dark bar (`#0b0f19`) with the white logo, so the logo appears
  as Brian designed it, white on dark; the rest of the site stays light.
- **Images in `public/`:** the logo is Brian's stacked joint-and-arc mark,
  taken from his original artwork. `logo-joint.png` (navy, for the light
  header) and `logo-joint-white.png` (white, for dark backgrounds) are 144px
  with transparent backgrounds; `favicon.png` is the mark on a white rounded
  tile (96px); `apple-touch-icon.png` is the original white-on-charcoal mark
  (512px, also the publisher logo in structured data). `og-default.jpg` is
  the 1200×630 share image for pages without a featured image (home, topics,
  About).

## Planned posts

`briefs/` holds a writing brief per planned post, plus the shared voice,
sourcing, and publishing rules in `briefs/README.md`. To draft one, point
Claude at a brief: "Write the post in `briefs/01-90-90-hip-stretch.md`,
following `briefs/README.md`."

## Migration notes

- Content converted from a WordPress export (13 posts, 2 pages: About, Write With Us).
- Post images (featured + inline) live in `public/images/posts/`, pulled from
  the WordPress media library export.
- `src/content/page/` holds the About and Write With Us pages, rendered by
  `src/pages/[page].astro`.
- The original "Write With Us" page had a Jetpack contact form (name, email,
  message). Jetpack forms don't exist outside WordPress, so it's replaced here
  with a plain `mailto:` link. If you want a real submit-to-inbox form, that
  needs a backend (a Vercel serverless function, Formspree, or a Zapier
  webhook like the one `motive-training` uses) — a decision for later, not
  blocking launch.
