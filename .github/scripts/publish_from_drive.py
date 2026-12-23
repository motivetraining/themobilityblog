#!/usr/bin/env python3
"""
Publish from Drive.

Scans a Drive queue folder for matched .md + image (.jpg/.jpeg/.png/.webp)
pairs (same base name), validates the markdown frontmatter against
themobilityblog's schema and voice rules, writes the post and its image
into the Astro content collection, commits, and moves the source files in
Drive to a processed/ folder. Validation failures leave files in place and
fail the run so the Actions failed-run email fires.

Adapted from motive-training's publish_from_drive.py. themobilityblog's
post schema is flatter: one .md file per post (not a directory), and a
single featuredImage field instead of a split featuredMedia/imageType/OG
system, so this version is simpler.
"""

import json
import os
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path

import yaml
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload


# === CONFIGURE TO MATCH YOUR REPO ===
# Astro content collection directory. Each post is a single file,
# src/content/post/<slug>.md. The file name is the URL slug.
POSTS_DIR = Path("src/content/post")
# Where featuredImage paths ("/images/posts/<file>") resolve to on disk.
IMAGES_DIR = Path("public/images/posts")
IMAGE_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")
# Site pages (About, Write With Us, ...) that posts may link to as /<slug>.
PAGES_DIR = Path("src/content/page")
# Non-post paths the site serves at the root.
SITE_PATHS = {"", "topics", "search", "rss.xml", "llms.txt"}
# ====================================


# Categories seen across existing posts. Not enforced by the Zod schema
# (categories has a default), but kept here so the queue catches a typo
# before it ships as a new, uninentional category.
KNOWN_CATEGORIES = {"Mobility", "Stretching", "Isometrics", "Posture"}

# Topic tag slugs, mirroring TOPICS in src/lib/topics.ts. Unlike categories,
# tags ARE enforced by the Zod schema (an unknown tag fails the site build),
# so the queue rejects an unknown tag here rather than shipping a broken build.
KNOWN_TAGS = {
    "fundamentals", "stretching", "isometrics", "assessment", "programming",
    "hips", "ankles", "spine", "posture", "frc-and-kinstretch",
    "pain-and-hypermobility", "coaching", "expert-roundups",
}

# Required by src/content.config.ts's post schema: fields with no .optional()
# or .default(). metaTitle, dateModified, featuredImage, imageAlt, and authorUrl
# are optional there; author, categories, tags, and published all have defaults, so
# none of them is required.
REQUIRED_FIELDS = {"title", "description", "date"}

# Every field the post schema accepts. Anything else is dropped here rather
# than carried into the repo, where Astro's Zod schema would silently strip
# it -- see motive-training's publish_from_drive.py for what happens when
# that's not caught upstream.
SCHEMA_FIELDS = {
    "title", "metaTitle", "description", "date", "dateModified",
    "featuredImage", "imageAlt", "author", "authorUrl", "categories", "tags", "published",
}

# Spellings seen for the last-updated date, in case a queued draft uses one.
UPDATED_DATE_ALIASES = ("DateModified", "date_modified", "modifiedDate", "lastModified", "updatedDate")

# src/pages/[slug].astro renders <title> as "{metaTitle or title} | The Mobility
# Blog". Google cuts a title at about 60 characters, so that is the budget for
# the whole string, suffix included.
TITLE_SUFFIX = " | The Mobility Blog"
MAX_SEARCH_TITLE = 60

# Frontmatter that ships as prose a reader or a search result shows, so it is
# held to the same voice rules as the body.
PROSE_FIELDS = ("title", "metaTitle", "description", "imageAlt")

QUEUE_FOLDER_ID = os.environ["DRIVE_QUEUE_FOLDER_ID"]
PROCESSED_FOLDER_ID = os.environ["DRIVE_PROCESSED_FOLDER_ID"]


def drive_service():
    creds_info = json.loads(os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"])
    creds = service_account.Credentials.from_service_account_info(
        creds_info,
        scopes=["https://www.googleapis.com/auth/drive"],
    )
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def list_queue(svc):
    result = svc.files().list(
        q=f"'{QUEUE_FOLDER_ID}' in parents and trashed=false",
        fields="files(id, name, mimeType, size)",
        pageSize=200,
    ).execute()
    return result.get("files", [])


def find_pairs(files):
    """Return (pairs, unpaired) for the queue.

    A post needs both its markdown and an image. Anything with only one half
    is returned as unpaired rather than dropped, since a doc whose image
    never got uploaded looks identical, from here, to one nobody meant to
    publish yet -- but it's the first case in practice, and dropping it
    silently means the post never ships and nothing ever says so.
    """
    by_stem = {}
    ignored = []
    for f in files:
        name = f["name"]
        suffix = Path(name).suffix.lower()
        if suffix != ".md" and suffix not in IMAGE_SUFFIXES:
            if f.get("mimeType") != "application/vnd.google-apps.folder":
                ignored.append((name, "not a .md or image file"))
            continue
        stem = Path(name).stem
        kind = "md" if suffix == ".md" else "img"
        by_stem.setdefault(stem, {})[kind] = f

    pairs, unpaired = [], list(ignored)
    for stem, items in by_stem.items():
        if "md" in items and "img" in items:
            pairs.append((items["md"], items["img"]))
        elif "md" in items:
            unpaired.append((items["md"]["name"], f"no matching image for {stem} in the queue"))
        else:
            unpaired.append((items["img"]["name"], f"no matching {stem}.md in the queue"))
    return pairs, unpaired


def download(svc, file_id):
    request = svc.files().get_media(fileId=file_id)
    buf = BytesIO()
    downloader = MediaIoBaseDownload(buf, request)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buf.getvalue()


def parse_frontmatter(md_bytes):
    text = md_bytes.decode("utf-8")
    if not text.startswith("---\n"):
        return None, None, "Missing opening frontmatter delimiter"
    end = text.find("\n---\n", 4)
    if end == -1:
        return None, None, "Unclosed frontmatter block"
    try:
        fm = yaml.safe_load(text[4:end])
    except yaml.YAMLError as e:
        return None, None, f"YAML parse error: {e}"
    body = text[end + 5:]
    return fm, body, None


def normalize_frontmatter(fm, image_name):
    """Adapt a queued draft's frontmatter to the site schema.

    Fills in featuredImage from the paired image if the draft omitted it,
    folds date-modified aliases onto dateModified, and drops anything the
    schema doesn't accept rather than letting Zod silently strip it later.
    """
    if not fm.get("featuredImage"):
        fm["featuredImage"] = f"/images/posts/{image_name}"

    for alias in UPDATED_DATE_ALIASES:
        value = fm.pop(alias, None)
        if value and not fm.get("dateModified"):
            fm["dateModified"] = value

    if "published" not in fm:
        fm["published"] = True

    unknown = sorted(set(fm) - SCHEMA_FIELDS)
    if unknown:
        print(f"  dropping fields not in post schema: {unknown}")
        for key in unknown:
            del fm[key]

    return fm


def serialize_frontmatter(fm, body):
    """Rebuild a markdown file from a (possibly normalized) frontmatter dict."""
    front = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True)
    return f"---\n{front}---\n{body}"


def coerce_date(raw_date):
    """Normalize a frontmatter date to a tz-aware datetime, or None if unparseable.

    PyYAML's safe_load implicitly parses unquoted ISO-8601-looking scalars into
    datetime.date/datetime.datetime, so raw_date may already be one of those
    instead of a string.
    """
    if isinstance(raw_date, datetime):
        return raw_date if raw_date.tzinfo else raw_date.replace(tzinfo=timezone.utc)
    if isinstance(raw_date, date):
        return datetime(raw_date.year, raw_date.month, raw_date.day, tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(raw_date))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def validate(fm, body, image_name, md_name):
    errors = []

    missing = REQUIRED_FIELDS - set(fm.keys())
    if missing:
        errors.append(f"Missing frontmatter fields: {sorted(missing)}")

    for field in ("title", "metaTitle"):
        value = str(fm.get(field) or "").strip()
        if value.endswith("."):
            errors.append(f"{field} ends with period: {value}")

    expected_image = f"/images/posts/{image_name}"
    if fm.get("featuredImage") != expected_image:
        errors.append(
            f"featuredImage mismatch: frontmatter='{fm.get('featuredImage')}' "
            f"but queued image is '{image_name}' (expected '{expected_image}')"
        )

    md_stem = Path(md_name).stem
    img_stem = Path(image_name).stem
    if md_stem != img_stem:
        errors.append(f"Filename stem mismatch: {md_stem} vs {img_stem}")

    categories = fm.get("categories") or []
    if not isinstance(categories, list):
        errors.append("categories must be a list")
    else:
        unknown_categories = sorted(set(categories) - KNOWN_CATEGORIES)
        if unknown_categories:
            print(f"  note: new categories not seen before: {unknown_categories}")

    tags = fm.get("tags") or []
    if not isinstance(tags, list):
        errors.append("tags must be a list")
    else:
        unknown_tags = sorted(set(map(str, tags)) - KNOWN_TAGS)
        if unknown_tags:
            errors.append(
                f"Unknown tags {unknown_tags}; add them to src/lib/topics.ts and KNOWN_TAGS first"
            )
        if not 1 <= len(tags) <= 3:
            errors.append(f"Give the post 1 to 3 tags (has {len(tags)}); see KNOWN_TAGS")

    raw_date = fm.get("date")
    if raw_date is not None and coerce_date(raw_date) is None:
        errors.append(f"Invalid date format: {raw_date}")

    raw_modified = fm.get("dateModified")
    if raw_modified is not None and coerce_date(raw_modified) is None:
        errors.append(f"Invalid dateModified format: {raw_modified}")

    # Voice rules, against the body and against the frontmatter a reader sees.
    # A body-only check let an em dash or an exclamation point through in a
    # title or a meta description, which is the text a search result shows.
    errors.extend(voice_errors(body, "body"))
    for field in PROSE_FIELDS:
        value = fm.get(field)
        if isinstance(value, str):
            errors.extend(voice_errors(value, field))

    errors.extend(check_search_title(fm))
    errors.extend(check_overwrite(fm, md_stem))

    for line in body.split("\n"):
        stripped = line.lstrip()
        if stripped.startswith("#") and stripped.rstrip().endswith("."):
            errors.append(f"Heading ends with period: {stripped.strip()}")
            break

    errors.extend(check_links(body, md_stem))
    errors.extend(check_authorship(fm, body))

    return errors


def voice_errors(text, where):
    """The house voice rules for one piece of text; `where` names it in the report."""
    errors = []
    if "—" in text:
        errors.append(f"Em dash found in {where}")
    # "![" is Markdown image syntax, not an exclamation point.
    if re.search(r"!(?!\[)", text):
        errors.append(f"Exclamation point found in {where}")
    if "**" in text:
        errors.append(f"Bold markdown found in {where}")
    if re.search(r"it'?s not (just )?[^.]*,? it'?s", text, re.IGNORECASE):
        errors.append(f"Antithesis construction found in {where} (not X, it's Y)")
    return errors


def check_search_title(fm):
    """Keep the <title> the site will render inside Google's 60 characters.

    The site adds " | The Mobility Blog" to metaTitle, or to title when there
    is no metaTitle, so the article half has 40 characters to work with.
    """
    base = str(fm.get("metaTitle") or fm.get("title") or "").strip()
    rendered = f"{base}{TITLE_SUFFIX}"
    if not base or len(rendered) <= MAX_SEARCH_TITLE:
        return []
    room = MAX_SEARCH_TITLE - len(TITLE_SUFFIX)
    field = "metaTitle" if fm.get("metaTitle") else "title"
    fix = (
        f"shorten metaTitle to {room} characters or fewer"
        if field == "metaTitle"
        else f"add a metaTitle of {room} characters or fewer (the title on the page can stay as it is)"
    )
    return [
        f"Search title is {len(rendered)} characters, over the {MAX_SEARCH_TITLE} Google shows: "
        f"'{rendered}'. The {field} is {len(base)} characters; {fix}"
    ]


def check_overwrite(fm, md_stem):
    """Refuse to replace a live post unless the draft says it is a revision.

    The file name is the address, so a queued draft named like a post that is
    already published would replace it without a word. A revision is told
    apart by dateModified, which the site's own rules ask for on any revised
    post: the draft has to carry one, and it cannot be older than the last
    change already live, or a stale copy would undo a newer edit. A draft
    replacing an unpublished file (published: false) is a first publish, not
    a revision, and passes.
    """
    live_path = POSTS_DIR / f"{md_stem}.md"
    if not live_path.exists():
        return []
    live_fm, _, err = parse_frontmatter(live_path.read_bytes())
    if err or not isinstance(live_fm, dict):
        live_fm = {}
    if live_fm.get("published") is False:
        return []

    draft_modified = coerce_date(fm.get("dateModified")) if fm.get("dateModified") is not None else None
    if draft_modified is None:
        return [
            f"A post is already published at /{md_stem} and this draft would replace it. "
            "If this is a revision of that post, add dateModified: with today's date and keep "
            "its original date:. If it is a new post, rename both files"
        ]
    live_changed = coerce_date(live_fm.get("dateModified") or live_fm.get("date"))
    if live_changed is not None and draft_modified.date() < live_changed.date():
        return [
            f"The post at /{md_stem} was last changed on {live_changed:%Y-%m-%d}, after this draft's "
            f"dateModified ({draft_modified:%Y-%m-%d}), so the draft looks older than what is live. "
            "Start from the live post, or set dateModified to today's date if this draft is the newer one"
        ]
    return []


def check_links(body, md_stem):
    """Catch placeholder and broken links before they ship.

    Every Markdown link target must be a full URL, a mailto:, an #anchor, or a
    site path. Site paths must resolve to a post, a page, or a topic, so a
    misspelled slug or a leftover placeholder like FLEXIBILITY_IS_RANGE_URL
    fails here instead of publishing as a dead link.
    """
    errors = []
    for target in re.findall(r"\]\(([^)\s]+)", body):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        if not target.startswith("/"):
            errors.append(f"Link target isn't a URL or a site path (placeholder?): {target}")
            continue
        path = target.split("#")[0].split("?")[0].strip("/")
        if path.startswith("images/"):
            continue
        if path.startswith("topics/"):
            if path.split("/", 1)[1] not in KNOWN_TAGS:
                errors.append(f"Link to unknown topic page: {target}")
            continue
        if path in SITE_PATHS or path == md_stem:
            continue
        if not ((POSTS_DIR / f"{path}.md").exists() or (PAGES_DIR / f"{path}.md").exists()):
            errors.append(f"Internal link to a page that doesn't exist: {target}")
    return errors


def check_authorship(fm, body):
    """Guest posts must name their author in frontmatter.

    Without author:, the byline and the article schema default to Brian
    Murray, and Brian's About the Author box is added to the end. A typed
    "*By Name*" line in the body would then contradict the byline.
    """
    errors = []
    author = str(fm.get("author") or "Brian Murray").strip()
    looks_guest = re.search(r"guest contributor|^#{2,3} About the Author\s*$", body, re.IGNORECASE | re.MULTILINE)
    if author == "Brian Murray" and looks_guest:
        errors.append(
            "Reads like a guest post (guest contributor / About the Author) but author: isn't set; "
            "it would publish under Brian Murray"
        )
    byline = re.search(r"^\s*[*_]By [^*_\n]+[*_]\s*$", body, re.MULTILINE)
    if byline:
        errors.append(
            f"Remove the typed byline '{byline.group(0).strip()}'; the byline comes from author: in frontmatter"
        )
    return errors


MAX_IMAGE_WIDTH = 1600


def shrink_image(path):
    """Cap a featured image at 1600px wide and recompress it in place.

    Drafts often arrive straight from a camera or an image generator at 3-5k
    pixels and several MB, which the site would otherwise serve as-is. The
    site never displays an image wider than 1000px, so 1600px covers 1.6x
    screens. Uses Pillow (installed by the workflow). This used to shell out
    to ImageMagick and skip quietly when it was missing, which it is on
    current GitHub runners, so oversized images shipped unnoticed; a missing
    Pillow now fails the run instead.
    """
    from PIL import Image, ImageOps

    suffix = path.suffix.lower()
    if suffix not in (".jpg", ".jpeg", ".png", ".webp"):
        return
    before = path.stat().st_size
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src)  # bake in camera rotation before EXIF is dropped
        if img.width > MAX_IMAGE_WIDTH:
            height = round(img.height * MAX_IMAGE_WIDTH / img.width)
            img = img.resize((MAX_IMAGE_WIDTH, height), Image.LANCZOS)
        if suffix in (".jpg", ".jpeg"):
            img.convert("RGB").save(path, "JPEG", quality=82, optimize=True, progressive=True)
        elif suffix == ".webp":
            img.save(path, "WEBP", quality=82)
        else:
            img.save(path, "PNG", optimize=True)
    with Image.open(path) as out:
        size = f"{out.width}x{out.height}"
    print(f"  shrank {path.name}: {before // 1024}KB -> {path.stat().st_size // 1024}KB ({size})")


def held_until(fm):
    """Return the post's publish date if it has not arrived yet, else None.

    A future date is a schedule, not a defect: the post stays in the Drive
    queue and the first daily run on or after that date picks it up.
    """
    post_date = coerce_date(fm.get("date"))
    if post_date is not None and post_date > datetime.now(timezone.utc):
        return post_date
    return None


def move_to_processed(svc, file_id):
    f = svc.files().get(fileId=file_id, fields="parents").execute()
    previous = ",".join(f.get("parents", []))
    svc.files().update(
        fileId=file_id,
        addParents=PROCESSED_FOLDER_ID,
        removeParents=previous,
        fields="id, parents",
    ).execute()


def report_failures(failures):
    """Surface rejected posts and flag the run as failed.

    Written into the Actions job summary and a marker file the workflow's
    final step turns into a non-zero exit, which fires GitHub's built-in
    failed-run email so a bad post never sits unnoticed in the queue.
    """
    lines = ["## ⚠️ Posts rejected — left in the Drive queue", ""]
    for name, reason in failures:
        lines.append(f"- **{name}** — {reason}")
    report = "\n".join(lines) + "\n"
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as fh:
            fh.write(report)
    Path("publish_failures.txt").write_text(report)


def report_unpaired(unpaired):
    """Surface queue files that never reach validation.

    Not a rejection -- nothing about them was judged -- but a file sitting
    here is a post that will never publish, so it has to be visible.
    """
    lines = ["## Queue files missing their counterpart", ""]
    for name, reason in unpaired:
        lines.append(f"- **{name}** — {reason}")
    report = "\n".join(lines) + "\n"
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as fh:
            fh.write(report)


def report_held(held):
    """Note scheduled posts in the job summary, without failing the run."""
    lines = ["## Posts held for a future publish date", ""]
    for name, when in held:
        lines.append(f"- **{name}** — scheduled for {when:%Y-%m-%d}")
    report = "\n".join(lines) + "\n"
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as fh:
            fh.write(report)


def archive_published(path="published_ids.txt"):
    """Move the Drive files for posts whose push has landed.

    Called from the workflow after git push succeeds, so a rejected push
    leaves the queue untouched and the post publishes on the next run.
    """
    ids_file = Path(path)
    if not ids_file.exists():
        print("No published ids to archive.")
        return
    svc = drive_service()
    moved = 0
    for line in ids_file.read_text().splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        for file_id in parts:
            try:
                move_to_processed(svc, file_id)
                moved += 1
            except Exception as exc:  # noqa: BLE001
                # A file that cannot be moved is not worth failing the run
                # over: the post is already published, and the leftover shows
                # up in the next run's unpaired report.
                print(f"Could not move {file_id} to Processed: {exc}")
    print(f"Archived {moved} file(s) to Processed.")


def main():
    svc = drive_service()
    files = list_queue(svc)
    pairs, unpaired = find_pairs(files)

    if not pairs and not unpaired:
        print("No complete pairs in queue.")
        return

    published = []
    failures = []
    held = []

    for md_file, img_file in pairs:
        stem = Path(md_file["name"]).stem
        print(f"\n--- Processing: {stem} ---")

        md_bytes = download(svc, md_file["id"])
        fm, body, err = parse_frontmatter(md_bytes)
        if err:
            print(f"Frontmatter error in {md_file['name']}: {err}")
            failures.append((md_file["name"], err))
            continue

        fm = normalize_frontmatter(fm, img_file["name"])
        errors = validate(fm, body, img_file["name"], md_file["name"])
        if errors:
            print(f"Validation failed for {md_file['name']}: {errors}")
            failures.append((md_file["name"], "; ".join(errors)))
            continue

        publish_on = held_until(fm)
        if publish_on:
            print(f"Held until {publish_on:%Y-%m-%d}: {md_file['name']}")
            held.append((md_file["name"], publish_on))
            continue

        POSTS_DIR.mkdir(parents=True, exist_ok=True)
        IMAGES_DIR.mkdir(parents=True, exist_ok=True)

        md_path = POSTS_DIR / f"{stem}.md"
        img_path = IMAGES_DIR / img_file["name"]

        img_bytes = download(svc, img_file["id"])
        md_path.write_bytes(serialize_frontmatter(fm, body).encode("utf-8"))
        img_path.write_bytes(img_bytes)
        shrink_image(img_path)

        subprocess.run(["git", "add", str(md_path), str(img_path)], check=True)
        published.append((stem, md_file["id"], img_file["id"]))
        print(f"Staged: {md_path}, {img_path}")

    if published:
        lines = ["Publish from Drive queue", ""]
        for stem, _, _ in published:
            lines.append(f"- {stem}")
        subprocess.run(["git", "commit", "-m", "\n".join(lines)], check=True)

        # The Drive files are deliberately NOT moved here. A commit is not a
        # publish: the push can still be rejected, and when it is, the commit
        # dies with the runner. The ids are handed to the workflow instead,
        # which moves them only after the push lands.
        Path("published_ids.txt").write_text(
            "".join(f"{md_id} {img_id}\n" for _, md_id, img_id in published)
        )
        print(f"\nStaged {len(published)} post(s) for publish.")
    elif held and not failures:
        print("\nNothing due yet; every queued post is held for a later date.")
    else:
        print("\nNothing valid to publish.")

    if unpaired:
        report_unpaired(unpaired)

    if held:
        report_held(held)

    if failures:
        report_failures(failures)


if __name__ == "__main__":
    if "--archive-published" in sys.argv:
        archive_published()
    else:
        main()
