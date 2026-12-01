import { SectionTabs } from "@/components/SectionTabs";
import { DocumentosView } from "@/components/tools/DocumentosView";

export default function Page() {
  return (
    <>
      <SectionTabs group="biblioteca" />
      <DocumentosView />
    </>
  );
}
