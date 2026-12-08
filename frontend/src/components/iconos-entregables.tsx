import {
  BookOpen,
  BrainCircuit,
  CalendarRange,
  ChartColumn,
  Database,
  FileCode2,
  FolderGit2,
  History,
  Network,
  Package,
  Palette,
  RefreshCw,
  Table2,
  Target,
} from "lucide-react";

import type { Icono } from "@/lib/entregables";

const ICONOS: Record<Icono, typeof BookOpen> = {
  datos: Table2,
  repo: FolderGit2,
  clasificacion: Target,
  cronograma: CalendarRange,
  base: Database,
  script: FileCode2,
  api: Network,
  interfaz: Palette,
  modelos: ChartColumn,
  metricas: BookOpen,
  prediccion: BrainCircuit,
  historial: History,
  reentrenamiento: RefreshCw,
  archivos: Package,
};

export function IconoEntregable({ icono, className = "size-5" }: { icono: Icono; className?: string }) {
  const Componente = ICONOS[icono];
  return <Componente className={className} aria-hidden />;
}
