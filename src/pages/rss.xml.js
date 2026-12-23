import rss from "@astrojs/rss";
import { getCollection } from "astro:content";

export async function GET(context) {
  const posts = (await getCollection("post", ({ data }) => data.published)).sort(
    (a, b) => b.data.date.valueOf() - a.data.date.valueOf()
  );
  return rss({
    title: "The Mobility Blog",
    description: "A place for mobility coaches to share what works, and why it works.",
    site: context.site,
    customData: "<language>en-us</language>",
    // Post addresses have no trailing slash (trailingSlash: "never" in
    // astro.config.mjs). Without this the feed adds one to every link, and
    // each click from a feed reader takes a redirect to the real address.
    trailingSlash: false,
    items: posts.map((post) => ({
      title: post.data.title,
      description: post.data.description,
      pubDate: post.data.date,
      link: `/${post.id}`,
      // The guid is the item's identity, not where a click goes. It keeps the
      // slashed form the feed has always used: change it and every feed
      // reader, and anything automated that watches the feed, sees all the
      // posts as new ones.
      customData: `<guid isPermaLink="true">${new URL(`/${post.id}/`, context.site).href}</guid>`,
      categories: post.data.categories,
    })),
  });
}
