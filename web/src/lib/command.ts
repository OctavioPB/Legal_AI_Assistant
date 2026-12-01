// Brand.md 12.2: what the command bar understands. Pure functions, tested in tests/command.test.ts.

/** Lower case, accents removed, spaces collapsed: "Código  Fiscal" -> "codigo fiscal". */
export function fold(s: string): string {
  return s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

/** "art 47 LFT", "artículo 2o.-A de la LIVA", "art. 123 constitucion" -> { article, law }; null when the
 *  text does not open with an article reference followed by a law. */
export function parseArticleRef(text: string): { article: string; law: string } | null {
  const m = fold(text).match(/^art(?:iculo|\.)?\s*(\d+\s*(?:o\.?)?(?:\s*-?\s*(?:bis|ter|quater|[a-z])\b)?)\s*(?:,|de la|del|de)?\s*([a-z].*)$/);
  if (!m) return null;
  const article = m[1].replace(/o\.?/, "").replace(/\s|-/g, "").toUpperCase().replace(/(\d)(BIS|TER|QUATER)/, "$1 $2");
  const law = m[2].trim();
  return law ? { article, law } : null;
}

/** A law matches when the query names its code ("LFT", "lft") or is part of its title ("trabajo",
 *  "codigo fiscal"). Short queries (< 3 letters) only match codes, so "a" lists nothing. */
export function lawMatches(law: { official_id: string; title: string }, query: string): boolean {
  const q = fold(query);
  if (!q) return false;
  const code = fold(law.official_id.replace(/_/g, " "));
  if (code === q || code.replace(/ /g, "") === q.replace(/ /g, "")) return true;
  if (q.length < 3) return false;
  return fold(law.title).includes(q);
}
