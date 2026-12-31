// Brian Murray: the one place his author facts live. The author page, the
// post byline and author box, every post's structured data, and llms.txt all
// read from here, so a new certification or a corrected date is one edit.
//
// Keep this to credentials Brian holds as a coach. No massage or LMT license.

const SITE = "https://www.themobilityblog.com";

export const COACHING_SINCE = 2009;
/**
 * The year Brian started Motive Training. The first Motive gym opened in Grand Rapids in 2019 and the South Austin
 * gym in January 2024, so never write that Motive opened, or was founded, in South Austin in this year. In text
 * search engines read, Motive is a "personal training gym", matching movewithpurpose.com.
 */
export const MOTIVE_FOUNDED = 2018;
/** Years coaching, counted at build time (17 in 2026). */
export const YEARS_COACHING = new Date().getFullYear() - COACHING_SINCE;

export const BRIAN_PATH = "/author/brian-murray";
export const BRIAN_URL = `${SITE}${BRIAN_PATH}`;
export const BRIAN_ID = `${BRIAN_URL}#person`;
export const BRIAN_MOTIVE_PROFILE = "https://www.movewithpurpose.com/trainer/brian-murray";
/** Headshot (Brian, 2026-12-30), the same photo as his Motive profile: the yellow-background portrait. */
export const BRIAN_PHOTO = "/images/authors/brian-murray-portrait.webp";
export const BRIAN_THUMB = "/images/authors/brian-murray-portrait-thumb.webp";

const FAS = { "@type": "Organization", name: "Functional Anatomy Seminars", url: "https://functionalanatomyseminars.com/" } as const;

interface Credential {
  /** Full name, as shown on the author page. */
  name: string;
  /** Short form, where the credential has one. */
  abbr?: string;
  issuer: { readonly "@type": "Organization"; readonly name: string; readonly url?: string };
}

export const CREDENTIALS: Credential[] = [
  { name: "Functional Range Conditioning Mobility Specialist", abbr: "FRCms", issuer: FAS },
  { name: "Functional Range Assessment", abbr: "FRA", issuer: FAS },
  { name: "Functional Range Strength Coach", abbr: "FRSC", issuer: FAS },
  { name: "KINSTRETCH Level I", issuer: FAS },
  { name: "KINSTRETCH Level II", issuer: FAS },
  { name: "FR Lower-Limb Certified", issuer: FAS },
  { name: "FR Spine Certified", issuer: FAS },
  { name: "WeckMethod Rotational Movement Training", issuer: { "@type": "Organization", name: "WeckMethod" } },
  {
    name: "Precision Nutrition Level 2 Certified Master Health Coach",
    issuer: { "@type": "Organization", name: "Precision Nutrition", url: "https://www.precisionnutrition.com/" },
  },
  {
    name: "ACE Certified Personal Trainer",
    issuer: { "@type": "Organization", name: "American Council on Exercise", url: "https://www.acefitness.org/" },
  },
];

/** The credentials as Brian lists them, for the author page. */
export const CREDENTIAL_LIST = [
  "Functional Range Conditioning Mobility Specialist (FRCms)",
  "Functional Range Assessment (FRA)",
  "Functional Range Strength Coach (FRSC)",
  "KINSTRETCH Level I and II",
  "FR Lower-Limb Certified",
  "FR Spine Certified",
  "WeckMethod (Rotational Movement Training)",
  "Precision Nutrition Level 2 Certified Master Health Coach",
  "ACE Certified Personal Trainer",
];

/** Credentials as one readable line each, e.g. "Functional Range Assessment (FRA)". */
export const credentialLabel = (c: Credential) => (c.abbr ? `${c.name} (${c.abbr})` : c.name);

export const JOB_TITLE = "Mobility Coach";

export const KNOWS_ABOUT = [
  "Mobility training",
  "Functional Range Conditioning",
  "Functional Range Assessment",
  "KINSTRETCH",
  "Controlled articular rotations",
  "End-range isometrics",
  "Stretching",
  "Joint health",
  "Strength training",
];

export const SAME_AS = [BRIAN_MOTIVE_PROFILE, "https://www.movewithpurpose.com/meet-the-founder"];

/** Short bio, used in schema descriptions. */
export const SHORT_BIO = `Mobility coach since ${COACHING_SINCE}. Started Motive Training in ${MOTIVE_FOUNDED} and runs its personal training gym in South Austin, TX. FRCms, FRA, and KINSTRETCH Level II, and a contributor to EliteFTS.`;

/** The full Person node: the author page's main entity, and every Brian post's author. */
export function brianPerson() {
  return {
    "@type": "Person",
    "@id": BRIAN_ID,
    name: "Brian Murray",
    url: BRIAN_URL,
    jobTitle: JOB_TITLE,
    description: SHORT_BIO,
    image: `${SITE}${BRIAN_PHOTO}`,
    worksFor: { "@type": "Organization", name: "Motive Training", url: "https://www.movewithpurpose.com/" },
    knowsAbout: KNOWS_ABOUT,
    hasCredential: CREDENTIALS.map((c) => ({
      "@type": "EducationalOccupationalCredential",
      name: credentialLabel(c),
      credentialCategory: "certification",
      recognizedBy: c.issuer,
    })),
    sameAs: SAME_AS,
  };
}

/** A light reference for places that only need to point at Brian (the WebSite node). */
export const brianRef = () => ({ "@type": "Person", "@id": BRIAN_ID, name: "Brian Murray", url: BRIAN_URL });
