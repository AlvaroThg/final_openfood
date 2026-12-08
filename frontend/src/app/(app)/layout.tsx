import type { ReactNode } from "react";

import { Armazon } from "@/components/armazon";

export default function AppLayout({ children }: { children: ReactNode }) {
  return <Armazon>{children}</Armazon>;
}
