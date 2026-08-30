import { env } from "@/lib/env"
import { supabase } from "@/lib/supabase"

const DEFAULT_TIMEOUT_MS = 15_000

type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE"

type RequestOptions = {
  auth?: boolean
  body?: unknown
  headers?: HeadersInit
  signal?: AbortSignal
  timeoutMs?: number
}

type ApiErrorParams = {
  body?: unknown
  cause?: unknown
  isNetworkError: boolean
  message: string
  status: number | null
}

export class ApiError extends Error {
  body: unknown
  isNetworkError: boolean
  status: number | null

  constructor(params: ApiErrorParams) {
    super(params.message, { cause: params.cause })
    this.name = "ApiError"
    this.body = params.body
    this.isNetworkError = params.isNetworkError
    this.status = params.status
  }
}

export function isNetworkError(error: unknown): boolean {
  return error instanceof ApiError && error.isNetworkError
}

function buildUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`
  return `${env.apiBaseUrl}${normalizedPath}`
}

function getResponseMessage(status: number, body: unknown): string {
  if (typeof body === "object" && body !== null) {
    if ("message" in body && typeof body.message === "string") {
      return body.message
    }
    if ("error" in body && typeof body.error === "string") {
      return body.error
    }
    if ("detail" in body && typeof body.detail === "string") {
      return body.detail
    }
  }

  return `Request failed with status ${status}`
}

async function readResponseBody(response: Response): Promise<unknown> {
  if (response.status === 204) {
    return undefined
  }

  const contentType = response.headers.get("content-type") ?? ""
  if (contentType.includes("application/json")) {
    return response.json()
  }

  return response.text()
}

function bindAbortSignals(
  controller: AbortController,
  signal: AbortSignal | undefined,
): () => void {
  if (!signal) {
    return () => {}
  }

  if (signal.aborted) {
    controller.abort(signal.reason)
    return () => {}
  }

  const abort = () => controller.abort(signal.reason)
  signal.addEventListener("abort", abort, { once: true })
  return () => signal.removeEventListener("abort", abort)
}

async function getBearerToken(): Promise<string | null> {
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token ?? null
}

async function requestJson<TResponse>(
  method: HttpMethod,
  path: string,
  options: RequestOptions = {},
): Promise<TResponse> {
  const controller = new AbortController()
  const timeoutId = globalThis.setTimeout(
    () => controller.abort(),
    options.timeoutMs ?? DEFAULT_TIMEOUT_MS,
  )
  const unbindAbort = bindAbortSignals(controller, options.signal)
  const headers = new Headers(options.headers)

  headers.set("Accept", "application/json")

  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json")
  }

  if (options.auth !== false) {
    const token = await getBearerToken()
    if (token) {
      headers.set("Authorization", `Bearer ${token}`)
    }
  }

  try {
    const response = await fetch(buildUrl(path), {
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      headers,
      method,
      signal: controller.signal,
    })
    const body = await readResponseBody(response)

    if (!response.ok) {
      throw new ApiError({
        body,
        isNetworkError: false,
        message: getResponseMessage(response.status, body),
        status: response.status,
      })
    }

    return body as TResponse
  } catch (error) {
    if (error instanceof ApiError) {
      throw error
    }

    throw new ApiError({
      cause: error,
      isNetworkError: true,
      message: controller.signal.aborted ? "Request timed out" : "Network request failed",
      status: null,
    })
  } finally {
    globalThis.clearTimeout(timeoutId)
    unbindAbort()
  }
}

export const http = {
  delete: <TResponse>(path: string, options?: RequestOptions) =>
    requestJson<TResponse>("DELETE", path, options),
  get: <TResponse>(path: string, options?: RequestOptions) =>
    requestJson<TResponse>("GET", path, options),
  patch: <TResponse>(path: string, body: unknown, options?: RequestOptions) =>
    requestJson<TResponse>("PATCH", path, { ...options, body }),
  post: <TResponse>(path: string, body: unknown, options?: RequestOptions) =>
    requestJson<TResponse>("POST", path, { ...options, body }),
  put: <TResponse>(path: string, body: unknown, options?: RequestOptions) =>
    requestJson<TResponse>("PUT", path, { ...options, body }),
}
