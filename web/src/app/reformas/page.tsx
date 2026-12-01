import { SectionTabs } from "@/components/SectionTabs";
import { ReformasView } from "@/components/tools/ReformasView";

export default function Page() {
  return (
    <>
      <SectionTabs group="boletin" />
      <ReformasView />
    </>
  );
}
