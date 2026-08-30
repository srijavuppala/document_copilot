import { http } from "@/lib/http"

type HealthResponse = {
  status: string
}

export const api = {
  getHealth: () => http.get<HealthResponse>("/health", { auth: false }),
}
