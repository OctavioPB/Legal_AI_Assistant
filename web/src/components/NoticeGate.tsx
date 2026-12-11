"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { getNoticeAcceptance } from "@/lib/api";

const OPEN = ["/login", "/privacidad"];

/** ADR-119: a visitor from the internet who has not accepted the current privacy notice is taken
 *  to it. Convenience only: the API itself refuses that visitor (`notice_required`), so an error
 *  here (not signed in, API down) simply does nothing. */
export function NoticeGate() {
  const path = usePathname();
  const router = useRouter();
  useEffect(() => {
    if (OPEN.some((p) => path === p || path.startsWith(`${p}/`))) return;
    let live = true;
    getNoticeAcceptance()
      .then((a) => {
        if (live && a.required && !a.accepted_at) router.replace("/privacidad");
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [path, router]);
  return null;
}
