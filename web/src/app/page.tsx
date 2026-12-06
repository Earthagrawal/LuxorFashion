import { Suspense } from "react";
import { Atelier } from "@/components/Atelier";
import { BagDrawer } from "@/components/BagDrawer";

export default function Home() {
  return (
    <Suspense>
      <Atelier />
      <BagDrawer />
    </Suspense>
  );
}
