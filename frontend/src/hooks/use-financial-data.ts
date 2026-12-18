import { useEffect, useMemo, useState } from "react";
import {
  type FinancialMovement,
  type KPIMetrics,
  type MonthlyDataPoint,
} from "@/lib/financial-types";
import { computeKPIs, computeMonthlyData } from "@/lib/financial-utils";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "";

const LOAD_ERROR_MESSAGE =
  "No se pudo cargar la informacion financiera. Revisa la API de backend.";

async function fetchFinancialData(
  signal: AbortSignal,
): Promise<FinancialMovement[]> {
  const response = await fetch(`${API_BASE_URL}/api/metrics`, { signal });
  if (!response.ok) {
    throw new Error(`Failed to fetch financial data: ${response.status}`);
  }
  return response.json();
}

export interface FinancialData {
  metrics: KPIMetrics | null;
  monthlyData: MonthlyDataPoint[];
  loading: boolean;
  error: string | null;
}

/**
 * Loads the financial movements once and derives the KPI and monthly series.
 * The request is aborted when the consumer unmounts, so a late response never
 * updates state on an unmounted component.
 *
 * Only the movements are kept in state; the KPIs and the monthly series are
 * derived from them.
 */
export function useFinancialData(): FinancialData {
  const [movements, setMovements] = useState<FinancialMovement[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    fetchFinancialData(controller.signal)
      .then((loaded) => {
        setMovements(loaded);
        setLoading(false);
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setError(LOAD_ERROR_MESSAGE);
        setLoading(false);
      });

    return () => controller.abort();
  }, []);

  // Four sums over the list: cheap enough to redo on every render.
  const metrics: KPIMetrics | null = movements ? computeKPIs(movements) : null;

  // Parses and formats a date per movement, so it is worth keeping. It also
  // hands the charts the same array on every render, and they only redraw
  // when the data really changes.
  const monthlyData = useMemo<MonthlyDataPoint[]>(
    () => (movements ? computeMonthlyData(movements) : []),
    [movements],
  );

  return { metrics, monthlyData, loading, error };
}
