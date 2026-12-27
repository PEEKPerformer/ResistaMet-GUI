// The map as files for a report: the figure as SVG and PNG, the spots as a
// CSV. The backend writes them beside the runs and answers with their names,
// so what is said to be saved is.

import { useState } from "react";
import { useApi } from "../../app/AppContext";
import { reasonText } from "../../lib/apiError";
import { fileToDataUrl, sceneToPng, sceneToSvgFile } from "../../lib/map/exportFigure";
import { figureTitles, layoutFigure, PRINT_PALETTE, type FigurePhoto } from "../../lib/map/figure";
import { useMapView } from "../../state/mapView";
import { useMapPhoto } from "../../state/mapPhoto";
import type { FourPoint } from "./useFourPoint";

export type Exported = { state: "busy" } | { state: "saved"; folder: string; files: string[] } | { state: "failed"; saved: string[]; reason: string };

const PNG_SCALE = 4;

export function useMapExport(fp: FourPoint, photo: FigurePhoto | null) {
  const api = useApi();
  const view = useMapView();
  const { photo: loaded } = useMapPhoto();
  const [exported, setExported] = useState<{ mapId: string; result: Exported } | null>(null);
  const { map, owner, outline } = fp;

  const run = async () => {
    if (map === null || owner === null || map.spots === undefined) return;
    const say = (result: Exported) => setExported({ mapId: map.map_id, result });
    const saved: string[] = [];
    say({ state: "busy" });
    try {
      // Inlined, or the file would point into this window.
      const picture = photo && loaded && view.exportPhoto ? { ...photo, href: await fileToDataUrl(loaded.file) } : null;
      const { scene } = layoutFigure({
        ...figureTitles(owner.sample, view.quantity, map.spots),
        outline: outline ?? { shape: "unbounded" },
        spacingMm: fp.spacingMm,
        arrayAngleDeg: fp.angleDeg,
        edgeWarnPct: fp.edgeWarnPct,
        spots: map.spots,
        quantity: view.quantity,
        labels: view.labels,
        cells: view.cells,
        photo: picture,
        palette: PRINT_PALETTE,
      });
      const table = await api.exportMapTable(map.map_id, owner.user);
      saved.push(table.file);
      for (const figure of [sceneToSvgFile(scene), await sceneToPng(scene, PNG_SCALE)]) {
        saved.push((await api.exportMapFigure(map.map_id, owner.user, view.quantity, figure)).file);
      }
      say({ state: "saved", folder: table.folder, files: saved });
    } catch (e) {
      say({ state: "failed", saved, reason: reasonText(e) });
    }
  };
  return { result: exported !== null && exported.mapId === map?.map_id ? exported.result : null, run, clear: () => setExported(null) };
}
