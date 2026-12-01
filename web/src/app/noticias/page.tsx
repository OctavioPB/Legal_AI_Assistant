import { SectionTabs } from "@/components/SectionTabs";
import { NoticiasView } from "@/components/tools/NoticiasView";

export default function Page() {
  return (
    <>
      <SectionTabs group="boletin" />
      <NoticiasView />
    </>
  );
}
