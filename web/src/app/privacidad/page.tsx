import { NoticeView, type NoticeInfo } from "@/components/NoticeView";

// ADR-119: public page (no session needed), so the notice can be read before signing in. The
// version and who runs this installation come from the API's settings; the text from the catalogs.
const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

export const dynamic = "force-dynamic";

async function info(): Promise<NoticeInfo | null> {
  try {
    const res = await fetch(`${API_URL}/notice`, { cache: "no-store" });
    return res.ok ? ((await res.json()) as NoticeInfo) : null;
  } catch {
    return null;
  }
}

export default async function Page() {
  return <NoticeView info={await info()} />;
}
